?
version 0.995
)
1
£
use load parameters
£
description for scenario A
£
description for scenario B
£
description for scenario C
;
feeder_d_img_m
320 108 26 20 1
10
20000  0.04  0.4  0  0  0  0.16  1.6  0.04  0.4  
F1;;;;;;;;;;;;
320 124
Feeder;2026 12 21 21 0 0 0 0
1  1  0  0
2
;
bush_a_img_m
320 140 192 8 1  -40  8
3
1000  0.95  1.05  
B3;;;;;;;;;;;;
352 128
bus;2026 12 21 21 0 0 0 1
1  1  0  0
2
;
wirev_a_img_m
336 128 8 16 1
0
.;;;;;;;;;;;;
381 256
wire;2026 12 21 21 0 0 0 2
1  1  0  0
2
;
wirev_a_img_m
368 144 8 32 1
0
.;;;;;;;;;;;;
381 256
wire;2026 12 21 21 0 0 0 3
1  1  0  0
2
;
imped_d_img_m
352 176 16 32 1
2
2  5  
Z1;;;;;;;;;;;;
381 256
Impedance;2026 12 21 21 0 0 0 4
1  1  0  0
2
;
unsymm_d_img_m
352 208 16 16 1
10
400  200  600  100  300  300  20  10  20000  1  
U1;;;;;;;;;;;;
381 256
Unsymmetrical load;2026 12 21 21 0 0 0 5
1  1  0  0
2
;
wirev_a_img_m
464 144 8 32 1
0
.;;;;;;;;;;;;
381 256
wire;2026 12 21 21 0 0 0 6
1  1  0  0
2
;
Trline_d_img_m
448 176 16 32 1
24
0.2  3E-6  0.4  10  0.5  1.2  0  0  0  0  0  0  0  0  0  0  0  0  0  0\
  0  0  0  0  
TL1;;;;;;;;;;;;
381 256
Transmission line/km;2026 12 21 21 0 0 0 7
1  1  0  0
2
;
OpenLine_a_img_m
448 208 16 16 1
0
.;;;;;;;;;;;;
381 256
Open line fault;2026 12 21 21 0 0 0 8
1  1  0  0
2
;
Load_d_img_m
448 224 28 24 1
4
1E6  20000  0.9  1  
Ld1;;;;;;;;;;;;
381 256
Load;2026 12 21 21 0 0 0 9
1  1  0  0
1 1 1 1
1 1 1 1
1 1 1 1
2
!
Impedance, unsymmetrical load and open line - ATP and EMTP export
#
 50.0
§
0
