// dst_reg++ between a multiply-add and its reader takes the wait away: GCC 7.94.0 leaves out an SFPNOP, and every lane is wrong on the card. See FND-053.
// With this repository: checks/v3/run.py docs/repro/gcc-faults/increment-no-wait --card --expect docs/repro/gcc-faults/increment-no-wait/expect.py
// Without it (not tried by us): put the statements of program() into the SFPU function of a compute kernel of tt-metal, fill dst_reg[0] of the eight lanes of each row
// with 1 to 8 and dst_reg[1] with 3 to 10, and read dst_reg[32]. Right is 808 10 34 78 148 250 390 574, which is a * b * b + a, moved by one lane. With the fault it is
// 80 3 8 15 24 35 48 63, which is a * b, moved. Run it in a loop of two or more passes: in the first one the instructions can come so slowly from memory that the wait is not needed.
// Or look at the assembly only: riscv-tt-elf-objdump shows sfpmul, sfpmad, ttincrwc, sfpshft2 with no sfpnop between the last three.
using namespace sfpi;
void program() {
  vFloat a = dst_reg[0], b = dst_reg[1];
  vFloat m = a * b;
  vFloat s = m * b + a;            // waits for m, so the hardware holds it back
  dst_reg++;                       // INCRWC goes to the matrix unit and passes the multiply-add that waits
  s = subvec_shflror1(s);          // reads what the register held before: the rotated m
  dst_reg[31] = s;                 // dst_reg[32], counted from the start
  TTI_SETRWC(ckernel::p_setrwc::CLR_NONE, 0, 0, 0, 0, ckernel::p_setrwc::SET_D);  // for the driver: dst_reg back to 0
}
