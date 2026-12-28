"""What the two programs of this folder leave behind."""
EXPECT = {'1_spoil': lambda x: {32: x[0]}, '2_known': lambda x: {32: x[0] + x[1], 63: x[2]}}
