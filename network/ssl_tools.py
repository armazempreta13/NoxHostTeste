"""
NoxHost — SSL Certificate Generator
Usa 'cryptography' (Python puro) como metodo primario.
Cai no openssl como fallback.
"""
import subprocess
import datetime
import logging
from pathlib import Path
from typing import Tuple

logger = logging.getLogger("NoxHost.ssl")

CERT_DIR = Path.home() / ".noxhost_certs"


def _cert_is_valid(cert_path: Path) -> bool:
    if not cert_path.exists():
        return False
    try:
        r = subprocess.run(
            ["openssl", "x509", "-enddate", "-noout", "-in", str(cert_path)],
            capture_output=True, text=True, timeout=5
        )
        if r.returncode != 0:
            return False
        date_str = r.stdout.strip().split("=", 1)[1]
        expiry   = datetime.datetime.strptime(date_str, "%b %d %H:%M:%S %Y %Z")
        return (expiry - datetime.datetime.utcnow()).days >= 30
    except Exception:
        # Se openssl nao existe, valida apenas pela existencia do arquivo
        return cert_path.exists() and (Path(str(cert_path).replace(".crt", ".key"))).exists()


def _gen_with_cryptography(cert_f: Path, key_f: Path):
    """Gera certificado self-signed usando a lib 'cryptography' (sem openssl binario)."""
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    import ipaddress

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME,            "BR"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME,       "NoxHost"),
        x509.NameAttribute(NameOID.COMMON_NAME,             "NoxHost"),
    ])

    now  = datetime.datetime.utcnow()
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=825))
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
            ]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    cert_f.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_f.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ))
    logger.info("Certificado SSL gerado com sucesso (cryptography).")


def _gen_with_openssl(cert_f: Path, key_f: Path):
    """Fallback: gera certificado via binario openssl."""
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048",
        "-keyout", str(key_f), "-out", str(cert_f),
        "-days", "365", "-nodes",
        "-subj", "/CN=NoxHost/O=NoxHost/C=BR",
    ], capture_output=True, check=True, timeout=20)
    logger.info("Certificado SSL gerado com sucesso (openssl).")


def gen_cert() -> Tuple[Path, Path]:
    """Gera ou reutiliza certificado SSL self-signed."""
    CERT_DIR.mkdir(parents=True, exist_ok=True)
    cert_f = CERT_DIR / "server.crt"
    key_f  = CERT_DIR / "server.key"

    if _cert_is_valid(cert_f):
        return cert_f, key_f

    logger.info("Gerando novo certificado SSL...")

    # Metodo 1: cryptography (Python puro, sem dependencia externa)
    try:
        _gen_with_cryptography(cert_f, key_f)
        return cert_f, key_f
    except ImportError:
        logger.warning("'cryptography' nao instalada. Tentando openssl...")
    except Exception as e:
        logger.warning(f"Falha ao gerar cert com cryptography: {e}. Tentando openssl...")

    # Metodo 2: openssl binario
    try:
        _gen_with_openssl(cert_f, key_f)
        return cert_f, key_f
    except Exception as e:
        raise RuntimeError(
            "Nao foi possivel gerar certificado SSL.\n"
            "Rode: pip install cryptography\n"
            f"Detalhe: {e}"
        )


def cert_days_left() -> int:
    cert_f = CERT_DIR / "server.crt"
    if not cert_f.exists():
        return -1
    try:
        r = subprocess.run(
            ["openssl", "x509", "-enddate", "-noout", "-in", str(cert_f)],
            capture_output=True, text=True, timeout=5
        )
        date_str = r.stdout.strip().split("=", 1)[1]
        expiry   = datetime.datetime.strptime(date_str, "%b %d %H:%M:%S %Y %Z")
        return (expiry - datetime.datetime.utcnow()).days
    except Exception:
        return -1
