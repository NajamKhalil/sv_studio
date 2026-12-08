"""Named event and synchronization-object scheduling regressions."""

import unittest

try:
    from .support import run_text
except ImportError:
    from support import run_text


class SynchronizationTests(unittest.TestCase):
    def check_run(self, source, expected):
        _, kernel, output, code = run_text("module tb; " + source + " endmodule", top="tb")
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertEqual(output.strip(), expected)

    def test_named_event_waits_for_trigger_not_elapsed_time(self):
        self.check_run("""
          event e;
          initial begin @(e); $display("WAKE=%0d", $time); $finish; end
          initial begin #2 ->e; end
        """, "WAKE=2")

    def test_event_trigger_before_wait_is_not_retained(self):
        self.check_run("""
          event e;
          initial begin ->e; #2 ->e; end
          initial begin #1 @(e); $display("WAKE=%0d", $time); $finish; end
        """, "WAKE=2")

    def test_bounded_mailbox_blocks_put_and_get(self):
        self.check_run("""
          mailbox m = new(1);
          initial begin m.put(7); m.put(9); $display("PUT=%0d", $time); end
          initial begin int v; #2 m.get(v); $display("GOT=%0d:%0d", $time, v);
                        m.get(v); $display("NEXT=%0d:%0d", $time, v); $finish; end
        """, "GOT=2:7\nPUT=2\nNEXT=2:9")

    def test_semaphore_key_count_and_wake(self):
        self.check_run("""
          semaphore s = new(0);
          initial begin s.get(2); $display("ACQUIRED=%0d", $time); $finish; end
          initial begin #1 s.put(1); #1 s.put(1); end
        """, "ACQUIRED=2")

    def test_nonblocking_methods_and_local_handles(self):
        self.check_run("""
          initial begin
            mailbox m = new(1);
            semaphore s = new(1);
            int v = 99;
            $display("EMPTY=%0d:%0d", m.try_get(v), v);
            $display("PUT=%0d", m.try_put(6));
            $display("FULL=%0d:%0d", m.try_put(7), m.num());
            $display("PEEK=%0d:%0d", m.try_peek(v), v);
            $display("GET=%0d:%0d", m.try_get(v), v);
            $display("KEY=%0d:%0d", s.try_get(1), s.try_get(1));
            $finish;
          end
        """, "EMPTY=0:99\nPUT=1\nFULL=0:1\nPEEK=1:6\nGET=1:6\nKEY=1:0")

    def test_invalid_operations_fail_visibly(self):
        for body, message in (
            ("initial ->missing;", "unknown named event"),
            ("semaphore s = new(0); initial s.put(0);", "must be positive"),
            ("mailbox m = new(0); initial m.no_such_method();", "unsupported"),
            ("mailbox m = new(0); initial m.get();", "requires one argument"),
        ):
            with self.subTest(body=body):
                _, kernel, _, code = run_text("module tb; " + body + " endmodule", top="tb")
                self.assertNotEqual(code, 0)
                self.assertIn(message, str(kernel.diag.items))


if __name__ == "__main__":
    unittest.main()
