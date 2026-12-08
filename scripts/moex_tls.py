"""TLS for public ISS MOEX requests only; never changes system trust."""
import functools
import hashlib
import ssl
import urllib.error
import urllib.parse
import urllib.request

ROOT_URL = "https://gu-st.ru/content/lending/russian_trusted_root_ca_pem.crt"
ROOT_SHA256 = "d26d2d0231b7c39f92cc738512ba54103519e4405d68b5bd703e9788ca8ecf31"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@functools.lru_cache(maxsize=1)
def moex_context():
    # The CA is fetched with ordinary TLS and checked against its pinned DER hash.
    with urllib.request.urlopen(ROOT_URL, timeout=20) as response:
        pem = response.read(32768).decode("ascii")
    der = ssl.PEM_cert_to_DER_cert(pem)
    if hashlib.sha256(der).hexdigest() != ROOT_SHA256:
        raise ValueError("Unexpected MOEX CA certificate fingerprint")
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cadata=pem)
    return ctx


def get_iss(url, headers=None, timeout=25):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "iss.moex.com":
        raise ValueError("MOEX-specific TLS is restricted to https://iss.moex.com")
    req = urllib.request.Request(url, headers=headers or {})
    def read(context):
        opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=context))
        with opener.open(req, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8")
    try:
        return read(ssl.create_default_context())
    except urllib.error.URLError as exc:
        if not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
    return read(moex_context())
