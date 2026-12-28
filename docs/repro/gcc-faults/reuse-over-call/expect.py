"""What the programs mean. Every load and store here is a copy of 32 bits."""
EXPECT = {'callee_stores': lambda x: {1: 0 * x[0], 32: 0 * x[0]}, 'callee_uses_register': lambda x: {1: x[0], 32: x[0], 33: x[2]}}
