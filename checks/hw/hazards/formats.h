// HAZ-067: two unpacks to Dst, the second with another output format, while the first is still writing. lasting.py defines the formats, the rows,
// GAP and the instruction texts. The first writes FIRST_ROW to FIRST_ROW + 15, which is compared with the same two unpacks far apart. The second
// goes elsewhere, so what is missing in the first area is the first one's own. Between them are the three WRCFG that change format, tile
// descriptor and address, two NOPs that WRCFG needs, and GAP.
#include "v3.h"
INLINE void set_up(int i) { for (int r = 0; r < 8; r++) TT_SFPLOAD(r, RAW, ckernel::ADDR_MOD_7, ROW_IN((i + r) & 31)); }
#include "unpack.h"
static_assert(THCON_SEC0_REG2_Out_data_format_ADDR32 == 72 && THCON_SEC0_REG0_TileDescriptor_ADDR32 == 64 && THCON_SEC0_REG5_Dest_cntx0_address_ADDR32 == 84);
void program() {
    {
        Unpack unpacker;    // sets the context for one unpack to Dst, and puts its words back at the end
        volatile std::uint32_t *cfg = ckernel::get_cfg_pointer();
        const unsigned format = cfg[72], tile = cfg[64], address = cfg[84];
        gpr(54, (format & ~0xfu) | FIRST_FORMAT); gpr(55, (tile & ~0xfu) | FIRST_FORMAT); gpr(56, address + 16 * (FIRST_ROW - UNPACK_ROW));
        gpr(57, (format & ~0xfu) | SECOND_FORMAT); gpr(58, (tile & ~0xfu) | SECOND_FORMAT); gpr(59, address + 16 * (SECOND_ROW - UNPACK_ROW));
        ckernel::tensix_sync();
        asm volatile(LOAD_REPLAY);
        tries(0, [] { asm volatile(RUN_REPLAY); });
        QUIET; ckernel::tensix_sync();
        cfg[72] = format; cfg[64] = tile; cfg[84] = address; (void)cfg[84];
    }
    TTI_SFPCONFIG(0, 15, 1); TTI_SFPNOP;
}
