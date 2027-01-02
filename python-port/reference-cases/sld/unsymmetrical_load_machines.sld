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
Feeder;2026 12 21 22 0 0 0 0
1  1  0  0
2
;
bush_a_img_m
320 140 192 8 1  -40  8
3
1000  0.95  1.05  
B3;;;;;;;;;;;;
352 128
bus;2026 12 21 22 0 0 0 1
1  1  0  0
2
;
wirev_a_img_m
336 128 8 16 1
0
.;;;;;;;;;;;;
381 256
wire;2026 12 21 22 0 0 0 2
1  1  0  0
2
;
wirev_a_img_m
368 144 8 32 1
0
.;;;;;;;;;;;;
381 256
wire;2026 12 21 22 0 0 0 3
1  1  0  0
2
;
unsymm_d_img_m
352 176 16 16 1
10
400  200  600  100  300  300  20  10  20000  1  
U1;;;;;;;;;;;;
381 256
Unsymmetrical load;2026 12 21 22 0 0 0 4
1  1  0  0
2
;
wirev_a_img_m
432 144 8 32 1
0
.;;;;;;;;;;;;
381 256
wire;2026 12 21 22 0 0 0 5
1  1  0  0
2
;
Asmot_d_img_m
416 176 22 27 1
10
20000  2E6  0.02  0.88  0.95  6  1.5E6  1  1  0  
Asm1;;;;;;;;;;;;
381 256
Asynchronous Motor or Generator;2026 12 21 22 0 0 0 6
1  1  0  0
2
;
Gener_d_img_m
464 112 26 32 1
39
20000  0.5  40  10  8  6  0.25  0.1  2  6  0.2  0.1  0.2  0.1  0  2E6 \
 0.8  0  1  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0\
  
G1;;;;;;;;;;;;
381 256
Generator;2026 12 21 22 0 0 0 7
1  1  0  0
2
!
Unsymmetrical load beside an induction motor and a generator
#
 50.0
§
0
