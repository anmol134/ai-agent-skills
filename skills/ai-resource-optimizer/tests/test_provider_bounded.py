"""Offline protocol and routing contract tests using only synthetic results."""
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import aroce
import provider
from store import Store


class ProviderBounds(unittest.TestCase):
    def transport(self, source=b"", deadline=2):
        proc = mock.Mock()
        proc.stdout = io.BytesIO(source)
        return provider._Transport(proc, time.monotonic() + deadline)

    def test_exact_frame_boundary_and_reported_aggregate(self):
        one = b'{"id":1,"result":{}}\n'
        with mock.patch.multiple(provider, MAX_FRAME=len(one), MAX_OUTPUT=len(one)):
            pipe = self.transport(one * 2)
            pipe._read()
            self.assertEqual(pipe.receive(1), {})
            with self.assertRaisesRegex(provider.ProtocolError, "output limit"):
                pipe.receive(2)

    def test_finite_reader_frame_count_and_size_limits(self):
        one = b'{"id":1,"result":{}}\n'
        for limits, data, prefix, error in [
            ({"MAX_FRAMES": 1}, one * 2, True, "output limit"),
            ({"MAX_FRAME": len(one)-1}, one, False, "frame size"),
            ({}, one[:-1], False, "termination"),
        ]:
            with self.subTest(limits=limits), mock.patch.multiple(provider, **({"MAX_PENDING": 8} | limits)):
                pipe = self.transport(data)
                pipe._read()
                if prefix:
                    self.assertEqual(pipe.receive(1), {})
                with self.assertRaisesRegex(provider.ProtocolError, error):
                    pipe.receive(1)

    def test_notifications_are_not_responses_and_ids_are_exact(self):
        pipe = self.transport()
        pipe.incoming.put(b'{"method":"test/status","params":{"ready":true}}')
        pipe.incoming.put(b'{"id":1,"result":{"ready":true}}')
        self.assertEqual(pipe.receive(1), {"ready": True})
        pipe.incoming.put(b'{"id":true,"result":{}}')
        with self.assertRaisesRegex(provider.ProtocolError, "response ID"):
            pipe.receive(1)

    def test_strict_json_and_response_object(self):
        for data in [b'[]', b'{"id":1,"result":{"score":NaN}}', b'{"id":1,"result":[]}', b'\xff']:
            with self.subTest(data=data):
                pipe = self.transport()
                pipe.incoming.put(data)
                with self.assertRaises(provider.ProtocolError):
                    pipe.receive(1)

    def test_full_queue_respects_single_shared_deadline(self):
        pipe = self.transport(deadline=.04)
        self.assertEqual(pipe.incoming.maxsize, provider.MAX_PENDING)
        pipe.send({"id": 1})
        with self.assertRaisesRegex(provider.ProtocolError, "timed out"):
            pipe.send({"id": 2})
        pipe.incoming.put(b'{"id":1,"result":{}}')
        with self.assertRaisesRegex(provider.ProtocolError, "timed out"):
            pipe.receive(1)

    def test_model_pages_are_ordered_and_item_limit_is_total(self):
        rpc = mock.Mock()
        first = {"data": [{"model": "one"}], "nextCursor": "second"}
        rpc.receive.return_value = {"data": [{"model": "two"}], "nextCursor": None}
        self.assertEqual([m["model"] for m in provider._models(rpc, first)], ["one", "two"])
        rpc.send.assert_called_once_with({"id": 3, "method": "model/list", "params": {"cursor": "second"}})
        with mock.patch.object(provider, "MAX_MODELS", 1), self.assertRaisesRegex(provider.ProtocolError, "item limit"):
            provider._models(rpc, first)

    def test_cursor_and_page_limits_stop_before_extra_request(self):
        for cursor in (["next"], "x" * (provider.MAX_CURSOR + 1)):
            rpc = mock.Mock()
            with self.assertRaisesRegex(provider.ProtocolError, "invalid .* cursor"):
                provider._models(rpc, {"data": [], "nextCursor": cursor})
            rpc.send.assert_not_called()
        first = {"data": [], "nextCursor": "a"}
        for next_cursor, limit, expected in [("a", 3, "cursor"), ("b", 2, "pagination limit")]:
            rpc = mock.Mock()
            rpc.receive.return_value = {"data": [], "nextCursor": next_cursor}
            with mock.patch.object(provider, "MAX_PAGES", limit), self.assertRaisesRegex(provider.ProtocolError, expected):
                provider._models(rpc, first)
            self.assertEqual(rpc.send.call_count, 1)

    def test_child_cleanup_wait_is_bounded_even_after_kill(self):
        pipe = self.transport()
        pipe.proc.poll.return_value = None
        pipe.proc.wait.side_effect = subprocess.TimeoutExpired("fixture", .5)
        with self.assertRaisesRegex(provider.ProtocolError, "did not exit"):
            pipe.close()
        pipe.proc.terminate.assert_called_once()
        pipe.proc.kill.assert_called_once()
        self.assertEqual(pipe.proc.wait.call_args_list, [mock.call(timeout=.5)] * 2)

    def test_read_only_round_trip_through_real_local_pipes(self):
        fixture = """import json, sys
for raw in sys.stdin:
    doc = json.loads(raw)
    method = doc['method']
    if method == 'initialize':
        data = {}
    elif method == 'initialized':
        continue
    elif method == 'model/list':
        data = {'data':[{'model':'fixture'}]}
    else:
        sys.exit(3)
    print(json.dumps({'id': doc['id'], 'result':data}), flush=True)
"""
        real_popen = subprocess.Popen
        children = []
        def fixture_popen(argv, **kwargs):
            self.assertEqual(argv, ["fixture", "app-server"])
            proc = real_popen([sys.executable, "-I", "-u", "-c", fixture], **kwargs)
            children.append(proc)
            return proc
        with mock.patch.object(provider, "executable", return_value="fixture"), mock.patch.object(provider.subprocess, "Popen", side_effect=fixture_popen):
            self.assertEqual(provider.request("model/list"), [{"model": "fixture"}])
        self.assertIsNotNone(children[0].returncode)


class CatalogReservation(unittest.TestCase):
    def test_provider_wait_allows_other_writer_and_rechecks_allowance(self):
        self.assert_route(concurrent_reservation=True)

    def test_catalog_reserves_once_after_read_only_lookup(self):
        self.assert_route(concurrent_reservation=False)

    def test_ambiguous_and_invalid_catalog_cannot_reserve(self):
        cases = [
            ([{"model": "one", "isDefault": True}, {"model": "two", "isDefault": True}], "ambiguous"),
            ([{"model": "one", "isDefault": True, "supportedReasoningEfforts": {}}], "invalid"),
            ([{"model": "one", "isDefault": "true"}], "absent"),
        ]
        with tempfile.TemporaryDirectory() as root:
            st = Store(root, Path(root) / "state")
            args = aroce.parser().parse_args(["-p", root, "route", "light", "--catalog", "--reserve"])
            try:
                for catalog, expected in cases:
                    with self.subTest(expected=expected), mock.patch.object(provider, "request", return_value=catalog):
                        with self.assertRaisesRegex(ValueError, expected):
                            aroce.project_command(args, st, {"ai_calls": 1})
                self.assertEqual(st.db.execute("SELECT count(*) FROM events WHERE kind='reservation'").fetchone()[0], 0)
            finally:
                st.db.close()

    def assert_route(self, concurrent_reservation):
        with tempfile.TemporaryDirectory() as root:
            state = Path(root) / "state"
            project = str(Path(root))
            args = aroce.parser().parse_args(["-p", project, "--state", str(state), "route", "light", "--catalog", "--reserve"])
            catalog = [{"model":"fixture", "isDefault":True, "supportedReasoningEfforts":[{"reasoningEffort":"low"}]}]
            def read(method):
                self.assertEqual(method, "model/list")
                self.assertFalse(st.db.in_transaction)
                if concurrent_reservation:
                    peer = Store(project, state)
                    try:
                        with peer.db:
                            peer.db.execute("PRAGMA busy_timeout=100")
                            peer.db.execute("BEGIN IMMEDIATE")
                            peer.event("reservation", {"model":"other"})
                    finally:
                        peer.db.close()
                return catalog
            st = Store(project, state)
            try:
                with mock.patch.object(provider,"request",side_effect=read) as request:
                    res = aroce.project_command(args, st, {"ai_calls":1})
                    request.assert_called_once_with("model/list")
                self.assertEqual(res["route"], "defer" if concurrent_reservation else "light")
                entries = st.db.execute("SELECT body FROM events WHERE kind='reservation'").fetchall()
                self.assertEqual(len(entries), 1)
                self.assertEqual(json.loads(entries[0][0])["model"], "other" if concurrent_reservation else "fixture")
            finally:
                st.db.close()
