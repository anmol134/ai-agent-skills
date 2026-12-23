import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'pilot'))
from freellm_adapter import Adapter, ProtocolError, Response


class MockGatewayAdapter(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.requests=[]
        self.catalog=[{'id':'alpha'},{'id':'auto'},{'id':'beta'}]
        self.answer=Response(200,{'X-Routed-Via':'route/alpha','X-Fallback-Attempts':'0',
                                  'Authorization':'fixture-not-a-secret'},
              {'choices':[{'message':{'role':'assistant','content':'17'}}],
               'usage':{'prompt_tokens':8,'completion_tokens':2}},
              cache_hit=False,cache_disabled_confirmed=True,compression_off_confirmed=True)
    def send(self, req):
        self.requests.append(req)
        if req.method=='GET':
            return Response(200,{}, {'data':self.catalog})
        if isinstance(self.answer,Exception):
            raise self.answer
        return self.answer
    def client(self, **options):
        return Adapter(self.send,approved={'alpha':'route/alpha'},clock=lambda:self.now,**options)
    def test_discovery_does_not_authorize_and_limit_not_bypassed(self):
        client=self.client()
        self.assertEqual(client.discover(),('alpha',))
        with self.assertRaises(ValueError):
            client.complete('beta','17')
        observed=client.complete('alpha','17')
        self.assertEqual(observed['record']['raw_answer'],'17')
        self.assertEqual(observed['verdict']['gross_tokens'],10)
        self.assertEqual(observed['record']['status'],'completed')
        self.assertEqual(client.complete('alpha','17')['reason'],'call_budget_exhausted')
        self.assertEqual(len(self.requests),2)
        self.assertNotIn('fixture-not-a-secret',str(observed))
        self.assertNotIn('Authorization',self.requests[1].headers)
        self.assertEqual(self.requests[1].headers['X-FreeLLM-Cache'],'off')
    def test_route_switch_or_missing_quarantines(self):
        for route in ('route/beta',''):
            value=copy.deepcopy(self.answer)
            value.headers['X-Routed-Via']=route
            self.answer=value
            client=self.client(); client.discover()
            self.assertEqual(client.complete('alpha','17')['record']['status'],'failed')
    def test_controlled_rate_limit_no_automatic_retry(self):
        client=self.client(max_calls=2); client.discover()
        self.answer=Response(429,{'Retry-After':'10'}, {})
        self.assertEqual(client.complete('alpha','17')['retry_after_seconds'],10)
        self.assertEqual(client.complete('alpha','17')['reason'],'rate_limited')
        self.assertEqual(len(self.requests),2)
        self.now+=10
        client.complete('alpha','17')
        self.assertEqual(len(self.requests),3)
    def test_timeout_has_no_automatic_repeat_and_no_error_leak(self):
        self.answer=TimeoutError('fixture private diagnostic')
        client=self.client(); client.discover()
        result=client.complete('alpha','17')
        self.assertEqual(result['record']['status'],'timeout')
        self.assertNotIn('diagnostic',str(result))
        self.assertEqual(len(self.requests),2)
    def test_duplicate_discovery_invalidates_prior_catalog(self):
        client=self.client(); client.discover()
        self.catalog.append({'id':'alpha'})
        with self.assertRaises(ProtocolError):
            client.discover()
        with self.assertRaises(ValueError):
            client.complete('alpha','17')
    def test_refuses_tool_output_and_redirects(self):
        value=copy.deepcopy(self.answer)
        value.payload['choices'][0]['message']['tool_calls']=[{'name':'unapproved'}]
        self.answer=value
        client=self.client(max_calls=2); client.discover()
        self.assertNotIn('raw_answer',client.complete('alpha','17')['record'])
        self.answer=Response(307,{'Location':'https://example.invalid'}, {})
        self.assertEqual(client.complete('alpha','17')['record']['status'],'failed')
        self.assertEqual(len(self.requests),3)
    def test_never_considers_auto_even_if_put_in_allowlist(self):
        with self.assertRaises(ValueError):
            Adapter(self.send,approved={'auto:profile':'route/alpha'})

    def test_concurrent_request_does_not_consume_an_extra_call(self):
        from threading import Event, Thread
        entered, release = Event(), Event()
        def transport(req):
            if req.method=='POST':
                entered.set()
                self.assertTrue(release.wait(2))
            return self.send(req)
        client=Adapter(transport,approved={'alpha':'route/alpha'})
        client.discover()
        outcomes=[]
        thread=Thread(target=lambda:outcomes.append(client.complete('alpha','17')))
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(client.complete('alpha','17')['reason'],'adapter_busy')
        finally:
            release.set()
            thread.join(3)
        self.assertEqual(outcomes[0]['record']['status'],'completed')
        self.assertEqual(len(self.requests),2)

    def test_reported_output_over_cap_is_not_clean(self):
        client=self.client(max_output_tokens=1); client.discover()
        result=client.complete('alpha','17')
        self.assertEqual(result['record']['status'],'failed')
        self.assertIn('output_budget_exceeded',result['verdict']['issues'])
        self.assertFalse(result['record']['gateway']['accounting_complete'])
        self.assertEqual(result['record']['stages']['baseline']['output_tokens']
                         if 'baseline' in result['record']['stages'] else
                         sum(x['output_tokens'] for x in result['record']['stages'].values()),2)
