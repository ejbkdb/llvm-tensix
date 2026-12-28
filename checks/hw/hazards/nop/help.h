// The unpack and the pack thread send SFPLOADI to the vector unit while the math thread tries a pair. They write 1 into the low half of L7, which no
// pair and no comparison uses, but for HAZ-017, where L7 holds that value anyway. Pushed with .ttinsn and not replayed: V3's driver uses the replay
// buffers of these threads itself. After every 256 they wait until the coprocessor has caught up, so that a STALLWAIT for an idle vector unit ends.
#pragma once
#include <cstdint>
#define HELP_MODE 0x30040                   // as in checks/hw/contention/help.h: 0 nothing yet, 0xff finished, 2 the unpack thread, 3 both
#define HELP_SEEN(t) (0x30050 + 16 * (t))
#if defined(LLK_TRISC_UNPACK) || defined(LLK_TRISC_PACK)
#define FOUR(X) X X X X
static void help(int thread) {
    using namespace ckernel;
    auto at = [](std::uint32_t a) { return reinterpret_cast<volatile std::uint32_t*>(a); };
    std::uint32_t last = 0;
    for (;;) {
        invalidate_data_cache();
        std::uint32_t m = load_blocking(at(HELP_MODE));
        if (m != last) { tensix_sync(); store_blocking(at(HELP_SEEN(thread)), m); last = m; }
        if (m == 0xff) { break; }
        if (m == 3 || (m == 2 && thread == 0)) { FOUR(FOUR(FOUR(FOUR(TTI_SFPLOADI(7, 10, 1);)))) tensix_sync(); }
    }
    tensix_sync();
    while (load_blocking(at(HELP_MODE)) == 0xff) { invalidate_data_cache(); }      // the next step must not see this one's end
    store_blocking(at(HELP_SEEN(thread)), 0);
}
#define HELP_HERE() help(COMPILE_FOR_TRISC)
#endif
#if defined(LLK_TRISC_MATH)
static void helpers(std::uint32_t m) {
    auto at = [](std::uint32_t a) { return reinterpret_cast<volatile std::uint32_t*>(a); };
    ckernel::store_blocking(at(HELP_MODE), m);
    for (int t = 0; t < 3; t += 2) { while (ckernel::load_blocking(at(HELP_SEEN(t))) != m) { ckernel::invalidate_data_cache(); } }
}
#endif
