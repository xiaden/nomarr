"""The calibration Nomarr ships: where each label's scores lie, so that a score means the same in every library."""

from __future__ import annotations

from typing import Final, NamedTuple


class Percentiles(NamedTuple):
    """The 5th and 95th percentile of one head output's pooled raw scores."""

    p5: float
    p95: float


#: Counts up when ``SHIPPED_PERCENTILES`` changes; every song is then given its moods again from its stored scores.
CALIBRATION_RELEASE: Final = 1

#: By model stem, one entry per output in output order (the labels are in ``KNOWN_MODELS``; a user may rename them).
#: Read from a histogram of 10,000 bins over the pooled raw scores (10% trimmed mean of the patches) of 46,668 songs.
#: Weighting every genre equally moves 1.7% of the moods and leaving out all rock or all metal 2.8%, while two copies
#: of the same recording differ in 4.5%, so the mix of that library does not show in the result.
SHIPPED_PERCENTILES: Final[dict[str, tuple[Percentiles, ...]]] = {
    "approachability_2c-discogs-effnet-1": (
        Percentiles(0.0096, 0.9378),  # Not mainstream
        Percentiles(0.0621, 0.9903),  # Mainstream
    ),
    "engagement_2c-discogs-effnet-1": (
        Percentiles(0.0013, 0.6011),  # Not captivating
        Percentiles(0.3988, 0.9986),  # Captivating
    ),
    "gender-msd-musicnn-1": (
        Percentiles(0.0307, 0.8849),  # High-pitch vocal
        Percentiles(0.115, 0.9692),  # Low-pitch vocal
    ),
    "mood_aggressive-msd-musicnn-1": (
        Percentiles(0.0, 0.9999),  # Aggressive
        Percentiles(0.0, 0.9999),  # Not aggressive
    ),
    "mood_happy-msd-musicnn-1": (
        Percentiles(0.001, 0.9546),  # Happy
        Percentiles(0.0453, 0.9989),  # Not happy
    ),
    "mood_party-msd-musicnn-1": (
        Percentiles(0.0281, 0.9996),  # Not party-like
        Percentiles(0.0003, 0.9718),  # Party-like
    ),
    "mood_relaxed-msd-musicnn-1": (
        Percentiles(0.0001, 0.9997),  # Not relaxed
        Percentiles(0.0002, 0.9998),  # Relaxed
    ),
    "mood_sad-msd-musicnn-1": (
        Percentiles(0.0273, 0.9997),  # Not sad
        Percentiles(0.0002, 0.9726),  # Sad
    ),
    "voice_instrumental-msd-musicnn-1": (
        Percentiles(0.0045, 0.8987),  # Instrumental only
        Percentiles(0.1012, 0.9954),  # Has vocals
    ),
}


class Cutoffs(NamedTuple):
    """Where a label's calibrated score reaches the loose, regular and strict tier."""

    loose: float
    regular: float
    strict: float


#: By model stem, one entry per output in output order, like ``SHIPPED_PERCENTILES``. Found from the songs of that
#: calibration whose calibrated score is 0.5 or more: strict is the score most of them have, which is 1.0 (the top
#: of the scale) for every label; regular is the median of the scores below strict; loose is the median of those
#: below regular. Recomputed together with the percentiles.
SHIPPED_CUTOFFS: Final[dict[str, tuple[Cutoffs, ...]]] = {
    "approachability_2c-discogs-effnet-1": (
        Cutoffs(0.6176, 0.7346, 1.0),  # Not mainstream
        Cutoffs(0.7482, 0.8865, 1.0),  # Mainstream
    ),
    "engagement_2c-discogs-effnet-1": (
        Cutoffs(0.6211, 0.7479, 1.0),  # Not captivating
        Cutoffs(0.8243, 0.9277, 1.0),  # Captivating
    ),
    "gender-msd-musicnn-1": (
        Cutoffs(0.6487, 0.7751, 1.0),  # High-pitch vocal
        Cutoffs(0.6314, 0.7479, 1.0),  # Low-pitch vocal
    ),
    "mood_aggressive-msd-musicnn-1": (
        Cutoffs(0.7135, 0.8932, 1.0),  # Aggressive
        Cutoffs(0.8354, 0.9795, 1.0),  # Not aggressive
    ),
    "mood_happy-msd-musicnn-1": (
        Cutoffs(0.6384, 0.7694, 1.0),  # Happy
        Cutoffs(0.6967, 0.8734, 1.0),  # Not happy
    ),
    "mood_party-msd-musicnn-1": (
        Cutoffs(0.7265, 0.9075, 1.0),  # Not party-like
        Cutoffs(0.6356, 0.7644, 1.0),  # Party-like
    ),
    "mood_relaxed-msd-musicnn-1": (
        Cutoffs(0.7913, 0.9424, 1.0),  # Not relaxed
        Cutoffs(0.7170, 0.9053, 1.0),  # Relaxed
    ),
    "mood_sad-msd-musicnn-1": (
        Cutoffs(0.7775, 0.9258, 1.0),  # Not sad
        Cutoffs(0.6388, 0.7901, 1.0),  # Sad
    ),
    "voice_instrumental-msd-musicnn-1": (
        Cutoffs(0.6271, 0.7692, 1.0),  # Instrumental only
        Cutoffs(0.7284, 0.8598, 1.0),  # Has vocals
    ),
}

#: How many songs the calibration was measured on.
CALIBRATION_SONGS: Final = 46_668

#: By model stem and output like ``SHIPPED_PERCENTILES``: how many of those songs scored in each 0.02 of the raw scale.
#: Only shown (Research draws it); no mood depends on it.
SHIPPED_SPREAD: Final[dict[str, tuple[str, ...]]] = {
    "approachability_2c-discogs-effnet-1": (
        (  # Not mainstream
            "5011 3766 2848 2247 2110 1736 1455 1383 1131 1043 1028 867 830 727 722 711 669 638 605 604 561 614 "
            "544 572 570 547 538 546 570 615 530 505 591 566 519 540 536 506 536 500 481 449 455 489 444 440 501 "
            "583 665 1024"
        ),
        (  # Mainstream
            "1024 665 583 501 440 444 489 455 449 481 500 536 506 536 540 519 566 591 505 530 615 570 546 538 547 "
            "570 572 544 614 561 604 605 638 669 711 722 727 830 867 1028 1043 1131 1383 1455 1736 2110 2247 2848 "
            "3766 5011"
        ),
    ),
    "engagement_2c-discogs-effnet-1": (
        (  # Not captivating
            "13186 5821 4028 2841 2362 1864 1540 1159 1048 870 744 685 569 531 519 479 461 408 420 429 431 445 "
            "436 411 454 464 438 433 448 384 403 378 316 269 215 195 165 123 92 88 53 21 17 10 7 4 3 0 1 0"
        ),
        (  # Captivating
            "0 1 0 3 4 7 10 17 21 53 88 92 123 165 195 215 269 316 378 403 384 448 433 438 464 454 411 436 445 "
            "431 429 420 408 461 479 519 531 569 685 744 870 1048 1159 1540 1864 2362 2841 4028 5821 13186"
        ),
    ),
    "gender-msd-musicnn-1": (
        (  # High-pitch vocal
            "1877 830 803 834 851 847 913 950 1005 997 1006 966 1035 1039 950 956 979 986 924 872 860 790 880 865 "
            "832 866 869 914 910 913 940 1028 1060 1140 1128 1215 1176 1247 1252 1276 1166 1146 1063 965 857 689 "
            "553 323 111 14"
        ),
        (  # Low-pitch vocal
            "14 111 323 553 689 857 965 1063 1146 1166 1276 1252 1247 1176 1215 1128 1140 1060 1028 940 913 910 "
            "914 869 866 832 865 880 790 860 872 924 986 979 956 950 1039 1035 966 1006 997 1005 950 913 847 851 "
            "834 803 830 1877"
        ),
    ),
    "mood_aggressive-msd-musicnn-1": (
        (  # Aggressive
            "17330 1731 1151 898 777 633 574 578 495 489 469 440 424 419 349 378 352 369 369 370 293 339 323 313 "
            "309 320 323 320 312 340 330 300 309 298 345 331 328 339 384 359 392 395 428 410 487 506 609 667 928 "
            "6736"
        ),
        (  # Not aggressive
            "6736 928 667 609 506 487 410 428 395 392 359 384 339 328 331 345 298 309 300 330 340 312 320 323 320 "
            "309 313 323 339 293 370 369 369 352 378 349 419 424 440 469 489 495 578 574 633 777 898 1151 1731 "
            "17330"
        ),
    ),
    "mood_happy-msd-musicnn-1": (
        (  # Happy
            "8006 2011 1422 1114 1013 880 812 793 699 754 699 719 676 641 652 674 642 674 640 681 623 668 598 636 "
            "681 674 695 683 632 646 699 772 672 680 690 697 744 736 787 795 796 779 833 755 809 853 846 925 1020 "
            "1042"
        ),
        (  # Not happy
            "1042 1020 925 846 853 809 755 833 779 796 795 787 736 744 697 690 680 672 772 699 646 632 683 695 "
            "674 681 636 598 668 623 681 640 674 642 674 652 641 676 719 699 754 699 793 812 880 1013 1114 1422 "
            "2011 8006"
        ),
    ),
    "mood_party-msd-musicnn-1": (
        (  # Not party-like
            "1909 968 809 731 644 629 696 646 569 636 537 624 598 634 623 601 605 577 599 540 558 612 558 568 576 "
            "625 556 616 580 608 603 600 614 606 577 688 650 645 663 679 681 708 830 860 924 1051 1159 1572 2274 "
            "10252"
        ),
        (  # Party-like
            "10252 2274 1572 1159 1051 924 860 830 708 681 679 663 645 650 688 577 606 614 600 603 608 580 616 "
            "556 625 576 568 558 612 558 540 599 577 605 601 623 634 598 624 537 636 569 646 696 629 644 731 809 "
            "968 1909"
        ),
    ),
    "mood_relaxed-msd-musicnn-1": (
        (  # Not relaxed
            "6748 1064 758 608 509 465 480 411 382 349 356 331 323 339 279 317 328 306 318 346 344 347 328 373 "
            "357 364 363 397 405 410 366 484 454 452 516 496 546 611 655 665 689 745 855 893 906 1126 1224 1511 "
            "2195 12574"
        ),
        (  # Relaxed
            "12574 2195 1511 1224 1126 906 893 855 745 689 665 655 611 546 496 516 452 454 484 366 410 405 397 "
            "363 364 357 373 328 347 344 346 318 306 328 317 279 339 323 331 356 349 382 411 480 465 509 608 758 "
            "1064 6748"
        ),
    ),
    "mood_sad-msd-musicnn-1": (
        (  # Not sad
            "1820 1230 840 664 598 544 511 502 394 378 397 409 411 413 349 417 397 373 397 451 432 411 403 434 "
            "430 473 463 449 467 530 513 514 523 555 554 579 690 657 732 804 825 882 973 1061 1212 1361 1552 1974 "
            "2858 11862"
        ),
        (  # Sad
            "11862 2858 1974 1552 1361 1212 1061 973 882 825 804 732 657 690 579 554 555 523 514 513 530 467 449 "
            "463 473 430 434 403 411 432 451 397 373 397 417 349 413 411 409 397 378 394 502 511 544 598 664 840 "
            "1230 1820"
        ),
    ),
    "voice_instrumental-msd-musicnn-1": (
        (  # Instrumental only
            "5679 2984 2499 2180 1932 1842 1654 1591 1415 1313 1148 1118 995 936 900 839 785 771 749 649 656 577 "
            "544 542 509 486 405 420 448 422 408 431 398 448 444 430 424 491 490 477 532 598 571 585 666 625 589 "
            "544 376 153"
        ),
        (  # Has vocals
            "153 376 544 589 625 666 585 571 598 532 477 490 491 424 430 444 448 398 431 408 422 448 420 405 486 "
            "509 542 544 577 656 649 749 771 785 839 900 936 995 1118 1148 1313 1415 1591 1654 1842 1932 2180 "
            "2499 2984 5679"
        ),
    ),
}
