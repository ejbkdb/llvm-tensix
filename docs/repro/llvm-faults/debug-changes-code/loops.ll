; Debug information changes the code. LLVM alone, nothing of Tensix.
;
; The loop %wait has a debug value of %bytes, n * 4. Loop strength reduction asks
; ScalarEvolution about it, to be able to repair the debug value later, and
; ScalarEvolution remembers that %bytes is 4 * n. Then loop-term-fold needs 4 * n
; for the end of the loop %copy. It takes %bytes if ScalarEvolution knows it, and
; makes a new shift if not. So the line with #dbg_value decides what comes out.
; LLVM visits the last loop of a function first, so %wait stands behind %copy.
; run.sh builds this file as it is, and without the line with #dbg_value.
; Repaired in our LLVM, 17357eade. The pinned LLVM still differs.

define void @f(ptr %out, ptr %p, i32 %n) nounwind !dbg !5 {
entry:
  %bytes = shl i32 %n, 2
  store volatile i32 %bytes, ptr %out, align 4
  %empty = icmp eq i32 %n, 0
  br i1 %empty, label %wait, label %copy

copy:
  %i = phi i32 [ 0, %entry ], [ %next, %copy ]
  %to = getelementptr inbounds nuw i32, ptr %p, i32 %i
  store volatile i32 0, ptr %to, align 4
  %next = add i32 %i, 1
  %end = icmp eq i32 %next, %n
  br i1 %end, label %wait, label %copy

wait:
    #dbg_value(i32 %bytes, !8, !DIExpression(), !9)
  %busy = load volatile i32, ptr %out, align 4
  %again = icmp ne i32 %busy, 0
  br i1 %again, label %wait, label %done

done:
  ret void
}

!llvm.dbg.cu = !{!0}
!llvm.module.flags = !{!2}

!0 = distinct !DICompileUnit(language: DW_LANG_C99, file: !1, isOptimized: true, emissionKind: FullDebug)
!1 = !DIFile(filename: "loops.c", directory: ".")
!2 = !{i32 2, !"Debug Info Version", i32 3}
!3 = !{null}
!4 = !DIBasicType(name: "unsigned int", size: 32, encoding: DW_ATE_unsigned)
!5 = distinct !DISubprogram(name: "f", scope: !1, file: !1, line: 1, type: !6, spFlags: DISPFlagDefinition | DISPFlagOptimized, unit: !0)
!6 = !DISubroutineType(types: !3)
!8 = !DILocalVariable(name: "bytes", scope: !5, file: !1, line: 2, type: !4)
!9 = !DILocation(line: 2, scope: !5)
