# A multiply and an add of constants. Mojo calculates the result on the host, before LLVM starts.
comptime V = SIMD[DType.float32, 32]


@export("constants")
def constants(result: MutPointer[V, _]) abi(.c):
    var a = V(0.1)
    var b = V(0.3)
    result[] = a * b + a
