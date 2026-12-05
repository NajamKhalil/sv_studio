"""End-to-end variable-size unpacked array regressions."""

import unittest

from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text
except ImportError:
    from support import run_text


class CollectionTests(unittest.TestCase):
    def simulate(self, body, expected):
        compilation, _, output, code = run_text("module tb;\n" + body + "\nendmodule")
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), expected)
        return compilation

    def test_dynamic_allocate_preserve_resize_delete_and_copy(self):
        self.simulate("""
int a[], b[];
initial begin
  $display("%0d", a.size());
  a = new[3]; a[0]=7; a[1]=8; a[2]=9;
  b=a; a[0]=10;
  a=new[5](a);
  $display("%0d %0d %0d %b", a.size(), a[0], b[0], a[4]);
  a=new[1](b);
  $display("%0d %0d", a.size(), a[0]);
  a.delete(); $display("%0d", a.size()); $finish;
end
""", "0\n5 10 7 x\n1 7\n0")

    def test_element_types_patterns_and_invalid_indices(self):
        self.simulate("""
bit [7:0] a[];
int signed_values[];
initial begin
  a=new[2]; a[0]='1; a[1]='x; a[9]=1; a[-1]=1;
  signed_values = '{-1, 4};
  $display("%0d %0d %0d %0d %0d", a[0], a[1], a[9], a[-1], signed_values[0]);
  $display("%0d %0d", $size(a), $bits(a)); $finish;
end
""", "255 0 0 0 -1\n2 16")

    def test_queue_methods_order_and_empty_result(self):
        self.simulate("""
int q[$];
int x;
initial begin
  q.push_back(2); q.push_front(1); q.push_back(4); q.insert(2,3);
  q.delete(1); x=q.pop_front();
  $display("%0d %0d %0d", x, q.pop_back(), q.pop_back());
  $display("%0d %b", q.size(), q.pop_front());
  q.push_back(9); q.delete(); $display("%0d",q.size()); $finish;
end
""", "1 4 3\n0 x\n0")

    def test_bounded_queue_end_index_slices_and_copy(self):
        self.simulate("""
int q[$:2], copy[$];
initial begin
  q = '{1,2,3}; q.push_back(4); q.push_front(0);
  q[$]=8; copy=q; q[0]=9;
  $display("%0d %0d %0d %0d", q.size(), q[0], q[$], copy[0]);
  copy=copy[1:$]; copy={copy, 7}; copy[copy.size()]=6;
  $display("%0d %0d %0d %0d",copy.size(),copy[0],copy[2],copy[$]);
  $finish;
end
""", "3 9 8 0\n4 1 7 6")

    def test_associative_integer_lookup_copy_and_ordered_traversal(self):
        self.simulate("""
int a[int], b[int];
int key, ok;
initial begin
  a[9]=90; a[-2]=20; a[3]=30; b=a; a[3]=31;
  $display("%0d %0d %0d %0d", a.num(), a.exists(9), a.exists(8), b[3]);
  ok=a.first(key); $display("%0d %0d",ok,key);
  ok=a.next(key); $display("%0d %0d",ok,key);
  ok=a.last(key); $display("%0d %0d",ok,key);
  ok=a.prev(key); $display("%0d %0d",ok,key);
  key=99; ok=a.next(key); $display("%0d %0d",ok,key);
  a.delete(3); a.delete(99); $display("%0d %0d",a.size(),b.size());
  a.delete(); $display("%0d",a.num()); $finish;
end
""", "3 1 0 30\n1 -2\n1 3\n1 9\n1 3\n0 99\n2 3\n0")

    def test_associative_string_keys_and_foreach(self):
        self.simulate("""
int a[string];
initial begin
  a["z"]=9; a["a"]=1; a[""]=3;
  $display("%0d %0d %0d",a.num(),a.exists("z"),a.exists("missing"));
  foreach(a[key]) $display("%s=%0d",key,a[key]);
  a.delete("a"); $display("%0d",a.num()); $finish;
end
""", "3 1 0\n=3\na=1\nz=9\n2")

    def test_string_key_variable_traversal_and_empty_key(self):
        self.simulate("""
int a[string];
string key;
int ok;
initial begin
  a["long-key"]=7; a[""]=1; a["z"]=9;
  ok=a.first(key); $display("%0d [%s] %0d",ok,key,a[key]);
  ok=a.next(key); $display("%0d [%s] %0d",ok,key,a[key]);
  ok=a.last(key); $display("%0d [%s] %0d",ok,key,a[key]);
  begin
    string local_key;
    local_key="z";
    ok=a.prev(local_key); $display("%0d [%s]",ok,local_key);
  end
  $finish;
end
""", "1 [] 1\n1 [long-key] 7\n1 [z] 9\n1 [long-key]")

    def test_locals_foreach_and_for_declarations_under_none(self):
        self.simulate("""
`default_nettype none
initial begin
  int a[];
  int q[$];
  a=new[3];
  for (int i=0; i<3; i++) a[i]=i+1;
  foreach(a[i]) begin
    if(i==1) continue;
    q.push_back(a[i]);
  end
  $display("%0d %0d %0d",q.size(),q[0],q[1]); $finish;
end
""", "2 1 3")

    def test_nba_captures_index_and_whole_array_value(self):
        self.simulate("""
int a[], b[];
int i;
initial begin
  a='{1,2}; b='{7,8}; i=0;
  a[i] <= 5; i=1; b<=a; a[1]=9;
  #1; $display("%0d %0d %0d %0d",a[0],a[1],b[0],b[1]); $finish;
end
""", "5 9 1 2")

    def test_array_changes_wake_events_and_combinational_readers(self):
        self.simulate("""
int a[];
int q[$];
int size, value;
always_comb begin size=q.size(); value=a[0]; end
initial begin
  a=new[1]; a[0]=3;
  #1; q.push_back(7);
  #1; $display("%0d %0d",size,value);
  a[0]<=5;
  #1; $display("%0d",value); $finish;
end
initial begin @(q); $display("queue changed"); end
""", "queue changed\n1 3\n5")

    def test_wildcard_associative_unknown_key_does_not_insert(self):
        self.simulate("""
bit a[*];
initial begin
  a[42]=1; a['x]=1;
  $display("%0d %b %b %b",a.num(),a[42],a[7],a['x]); $finish;
end
""", "1 1 0 0")

    def test_invalid_runtime_operations_fail(self):
        for body in (
            "int a[]; initial a=new[-1];",
            "int a[]; initial a=new['x];",
            "int a[$]; initial a=new[2];",
            "int a[]; initial a.push_back(1);",
            "int a[$]; initial a.insert(1);",
            "int a[]; initial a=1;",
        ):
            with self.subTest(body=body):
                _, _, _, code = run_text("module tb; " + body + " endmodule")
                self.assertNotEqual(code, 0)

    def test_multidimensional_arrays_are_rejected_explicitly(self):
        with self.assertRaises(DiagnosticError):
            run_text("module tb; int a[][]; endmodule")


if __name__ == "__main__":
    unittest.main()
