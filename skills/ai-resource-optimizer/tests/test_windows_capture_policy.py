"""Platform-neutral fixtures for Windows pipe polling. No Win32 runtime claim."""
import pathlib
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import supervise


class WindowsCapturePolicy(unittest.TestCase):
    def fixture(self, poll, counts, timeout=2, cap=8):
        child=mock.Mock()
        child.poll.side_effect=poll
        child.wait.side_effect=subprocess.TimeoutExpired('child',.01)
        available=mock.Mock(side_effect=counts)
        read=mock.Mock(side_effect=lambda n:b'x'*n)
        output=[]
        result=supervise._capture_windows(child,read,available,output.append,time.monotonic()+timeout,cap)
        return result, output, read, child, available

    def test_exited_child_with_idle_inherited_pipe_needs_no_eof(self):
        result,output,read,child,available=self.fixture([0],[0])
        self.assertEqual((result,output),((0,b''),[]))
        self.assertEqual(available.call_count,1)
        read.assert_not_called()
        child.wait.assert_not_called()

    def test_drain_final_buffer_then_exit(self):
        result,output,read,_,_=self.fixture([0,0],[4,0])
        self.assertEqual((result,output),((0,b''),[b'xxxx']))
        read.assert_called_once_with(4)

    def test_wait_while_child_alive_and_pipe_idle(self):
        result,output,read,child,_=self.fixture([None,None,0],[0,2,0])
        self.assertEqual((result,output),((0,b''),[b'xx']))
        child.wait.assert_called_once()
        read.assert_called_once_with(2)

    def test_cap_within_one_read_after_exit(self):
        result,output,read,_,_=self.fixture([0],[9])
        self.assertEqual((result,output),((125,supervise.TRUNCATED),[b'x'*8]))
        read.assert_called_once_with(9)

    def test_exact_boundary_with_normal_eof(self):
        result,output,read,_,_=self.fixture([0,0],[8,None])
        self.assertEqual((result,output),((0,b''),[b'x'*8]))
        read.assert_called_once_with(8)

    def test_timeout_before_read_if_process_still_live(self):
        result,output,read,_,available=self.fixture([None],[100],timeout=-1)
        self.assertEqual((result,output),((124,supervise.TIMEOUT),[]))
        read.assert_not_called()
        available.assert_not_called()

    def test_empty_read_after_positive_peek_is_capture_failure(self):
        child=mock.Mock()
        child.poll.return_value=0
        result=supervise._capture_windows(child,lambda n:b'',lambda:2,self.fail,time.monotonic()+1,8)
        self.assertEqual(result,(126,supervise.CAPTURE_FAILURE))
