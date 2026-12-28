// Fixed settings of V3's driver. The kernel library's test starter (trisc.cpp) expects this header.
#pragma once
#include <cstdint>
#include <type_traits>

#include "llk_defs.h"
#include "tensix_types.h"

#define RUNTIME_PARAMETERS [[maybe_unused]] const struct RuntimeParams&
struct RuntimeParams {
    std::uint32_t unused;
};
constexpr bool is_fp32_dest_acc_en = true;
constexpr auto dest_sync = ckernel::DstSync::SyncHalf;
