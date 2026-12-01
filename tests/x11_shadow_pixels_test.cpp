// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "X11Shadow.hpp"
#include <QImage>
#include <cstring>
#include <iostream>

int main() {
    // Independent Qt reference, as in KWin's X11 shadow -> GLTexture upload.
    // Exercise every channel value at every alpha, including transparent colors.
    QImage source(256,256,QImage::Format_ARGB32);
    for(int alpha=0;alpha<256;++alpha)for(int value=0;value<256;++value)
        source.setPixel(value,alpha,qRgba(value,(value*17)&255,(value*73)&255,alpha));
    const auto reference=source.convertToFormat(QImage::Format_ARGB32_Premultiplied);
    std::vector<uint8_t> pixels(source.constBits(),source.constBits()+source.sizeInBytes());
    BwmX11::premultiply(pixels);
    int maximum=0;
    for(size_t p=0;p<pixels.size();++p)
        maximum=std::max(maximum,std::abs(int(pixels[p])-int(reference.constBits()[p])));
    // Qt's SIMD conversion may differ by one rounding unit from integer qPremultiply.
    // Keep an explicit bound; a missing/double premultiplication differs far more.
    if(maximum>1){std::cerr<<"Qt conversion maximum error: "<<maximum<<'\n';return 1;}
    std::cout<<"65536 ARGB colors within one native Qt unit; maximum="<<maximum<<'\n';
}
