; x = a * b, then x gets the sum, and the product is stored as well, where c is negative. The other lanes keep the rounded product.
; The same as again_masked.cc, as LLVM IR.
; Spec: MRG-101, MRG-103, MSK-045
define void @program() {
  %a.i = call <32 x i32> @llvm.riscv.tt.sfpload(ptr null, <32 x i32> poison, i32 0, i32 0, i32 7)
  %a = bitcast <32 x i32> %a.i to <32 x float>
  %b.i = call <32 x i32> @llvm.riscv.tt.sfpload(ptr null, <32 x i32> poison, i32 2, i32 0, i32 7)
  %b = bitcast <32 x i32> %b.i to <32 x float>
  %c.i = call <32 x i32> @llvm.riscv.tt.sfpload(ptr null, <32 x i32> poison, i32 4, i32 0, i32 7)
  %c = bitcast <32 x i32> %c.i to <32 x float>
  %d.i = call <32 x i32> @llvm.riscv.tt.sfpload(ptr null, <32 x i32> poison, i32 6, i32 0, i32 7)
  %d = bitcast <32 x i32> %d.i to <32 x float>
  %p = fmul contract <32 x float> %a, %b
  %p.i = bitcast <32 x float> %p to <32 x i32>
  call void @llvm.riscv.tt.sfpstore(ptr null, <32 x i32> %p.i, i32 66, i32 0, i32 7)
  call void @llvm.riscv.tt.sfppushc(i32 0)
  call void @llvm.riscv.tt.sfpsetcc(<32 x i32> %c.i, i32 0)
  %q = fadd contract <32 x float> %p, %d
  %old = bitcast <32 x float> %p to <32 x i32>
  %q.i = bitcast <32 x float> %q to <32 x i32>
  %x = call <32 x i32> @llvm.riscv.tt.sfpassign.lv(<32 x i32> %old, <32 x i32> %q.i)
  call void @llvm.riscv.tt.sfppopc(i32 0)
  call void @llvm.riscv.tt.sfpstore(ptr null, <32 x i32> %x, i32 64, i32 0, i32 7)
  ret void
}
