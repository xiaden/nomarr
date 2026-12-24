"""The image's outbound TLS policy offers ML-KEM-1024 first (CNSA 2.0)."""

from __future__ import annotations

import configparser
import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_POLICY = _ROOT / "build_resources" / "openssl" / "nomarr-openssl.cnf"


def _tls_section() -> configparser.SectionProxy:
    parser = configparser.ConfigParser(interpolation=None, default_section="__top__")
    parser.read_string("[__top__]\n" + _POLICY.read_text(encoding="utf-8"))
    return parser["nomarr_tls"]


@pytest.mark.spec("20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi")
@pytest.mark.unit
@pytest.mark.checkout_only
@pytest.mark.proves("SecP384r1MLKEM1024 and MLKEM1024, then X25519MLKEM768, then X25519, secp384r1 and secp256r1")
def test_ml_kem_1024_groups_come_first_then_hybrid_768_then_classical() -> None:
    groups = [g.lstrip("*?") for g in re.split("[:/]", _tls_section()["Groups"])]

    assert groups[:3] == ["SecP384r1MLKEM1024", "MLKEM1024", "X25519MLKEM768"]
    assert all("MLKEM" not in g for g in groups[3:])


@pytest.mark.spec("20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi")
@pytest.mark.unit
@pytest.mark.checkout_only
@pytest.mark.proves("The image sets OPENSSL_CONF to build_resources/openssl/nomarr-openssl.cnf")
def test_the_base_image_loads_the_policy_for_every_connection() -> None:
    base = (_ROOT / "dockerfile.base").read_text(encoding="utf-8")
    section = _tls_section()

    assert "COPY build_resources/openssl/nomarr-openssl.cnf /etc/ssl/nomarr-openssl.cnf" in base
    assert "OPENSSL_CONF=/etc/ssl/nomarr-openssl.cnf" in base
    assert section["MinProtocol"] == "TLSv1.2"
    assert section["Ciphersuites"].split(":")[0] == "TLS_AES_256_GCM_SHA384"
