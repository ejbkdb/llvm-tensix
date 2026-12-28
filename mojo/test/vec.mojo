# The kind of code the port must handle: Mojo's own vector arithmetic, 32 lanes of 32-bit floats.
comptime V = SIMD[DType.float32, 32]


@export("muladd")
def muladd(
    a: ImmPointer[V, _],
    b: ImmPointer[V, _],
    c: ImmPointer[V, _],
    result: MutPointer[V, _],
) abi(.c):
    result[] = a[] * b[] + c[]
