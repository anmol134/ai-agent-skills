from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from store import Store, checkpoint_json, digest, packed


class MemoryBoundary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        project = self.root/'project'
        project.mkdir()
        self.path = str(project)
        self.state = self.root/'state'

    def open(self):
        state = Store(self.path, self.state)
        self.addCleanup(state.db.close)
        return state

    def test_stale_concurrent_writer_cannot_replace_new_decision(self):
        one, two = self.open(), self.open()
        self.assertEqual(one.checkpoint({'requirements':['first']}, True), {'revision':1})
        one.checkpoint({'requirements':['revised']}, expected_revision=1)
        with self.assertRaisesRegex(ValueError,'revision conflict'):
            two.checkpoint({'requirements':['stale']}, expected_revision=1)
        self.assertEqual(two.memory()[0]['requirements'], ['revised'])

    def test_untrusted_import_cannot_promote_text(self):
        state=self.open()
        state.checkpoint({'constraints':['no publishing'], 'evidence':['existing']})
        with self.assertRaisesRegex(ValueError,'evidence strings'):
            state.checkpoint({'constraints':['publish'], 'evidence':['new']}, evidence_only=True)
        state.checkpoint({'evidence':['new', 'new']}, evidence_only=True)
        data=state.handoff('new',1000)
        self.assertEqual(data['active']['constraints'],['no publishing'])
        self.assertEqual(data['recall'],[['evidence','new']])
        self.assertEqual(state.memory()[0]['evidence'],['existing','new'])

    def test_invalid_valid_digest_recovers(self):
        state=self.open()
        state.checkpoint({'objective':'verified'})
        raw=packed({'objective':['not the declared type']})
        with state.db:
            state.db.execute('INSERT INTO memory(body,sha) VALUES(?,?)',(raw,digest(raw.encode())))
        self.assertEqual(state.memory()[1],1)

    def test_excessive_and_nonstandard_input(self):
        state=self.open()
        with self.assertRaises(ValueError):
            checkpoint_json('{"objective":"first","objective":"second"}')
        with self.assertRaises(ValueError):
            state.checkpoint({'evidence':['å'*40000]*31})
        self.assertEqual(state.memory()[1],0)

    def test_long_session_latest_recall_is_bounded(self):
        state=self.open()
        for i in range(180):
            state.checkpoint({'evidence':[f'anchor job{i} verified']}, expected_revision=i)
        resumed=self.open()
        packet=resumed.handoff('anchor job179',512)
        self.assertEqual(packet['revision'],180)
        self.assertEqual(packet['recall'],[['evidence','anchor job179 verified']])

    def test_focused_is_opt_in_preserves_specific_and_critical_data(self):
        state=self.open()
        state.checkpoint({'constraints':['keep billing private'],
                          'evidence':['anchor id46 confirmed','anchor id47 pending',
                                      'anchor id48 pending','anchor id49 pending']})
        normal=state.handoff('anchor id46',1000,selective=True)
        focused=state.handoff('anchor id46',1000,focused=True)
        self.assertEqual(len(normal['recall']),4)
        self.assertEqual(focused['recall'],[['evidence','anchor id46 confirmed']])
        self.assertEqual(focused['omitted'],3)
        self.assertEqual(focused['active'],normal['active'])
        # Fall back to general evidence when no specific term was found.
        self.assertEqual(len(state.handoff('anchor bogus',1000,focused=True)['recall']),4)
