// Runs tt-metal's own loader on each ELF: read, make it runnable from any address, write the result, pack it for the card.
// These are the steps of ll_api::memory's constructor (tt_memory.cpp). That one also asks for the machine's cards, so the steps are called here.
// Packing is what refuses a kernel with absolute addresses left in its data, for example in a jump table.
// Reads "in<TAB>out" lines. Prints "ok<TAB>in" or "bad<TAB>in<TAB>reason".
#include <cstddef>
#include <cstdint>
#include <exception>
#include <iostream>
#include <string>
#include "tt_metal/llrt/tt_elffile.hpp"
#include "tt_metal/llrt/tt_memory.h"

int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        auto tab = line.find('\t');
        std::string in = line.substr(0, tab), out = line.substr(tab + 1);
        try {
            ll_api::ElfFile elf;
            elf.ReadImage(in);
            elf.MakeExecuteInPlace();
            elf.WriteImage(out);
            ll_api::memory::from_segments(elf.GetSegments(), ll_api::memory::Loading::CONTIGUOUS_XIP);
            std::cout << "ok\t" << in << "\n";
        } catch (const std::exception& e) {
            std::string why = e.what();
            for (char& c : why) {
                if (c == '\n' || c == '\t') { c = ' '; }
            }
            std::cout << "bad\t" << in << "\t" << why.substr(0, 400) << "\n";
        }
    }
}
