"""Eén gebruiker uit de compose. Sessie is een ondertekende cookie; de sleutel staat in /data/secret."""
import hashlib
import hmac
import os
import secrets
import time

from itsdangerous import BadSignature, URLSafeTimedSerializer

COOKIE = "ping_session"
SESSION_SECONDS = 30 * 24 * 3600
CODE_WINDOW, CODE_TRIES = 15 * 60, 10  # foute codes per kwartier, voor alle adressen samen


def _sha(s):
    return hashlib.sha256(str(s).encode()).digest()


class Auth:
    def __init__(self, data_dir, user, password):
        self.user_hash, self.pass_hash, self.user = _sha(user), _sha(password), user
        key = None
        path = os.path.join(data_dir, "secret") if data_dir else None
        if path:
            try:
                with open(path, "rb") as f:
                    key = f.read()
            except OSError:
                pass
        if not key or len(key) < 32:
            key = secrets.token_bytes(48)
            if path:
                try:
                    os.makedirs(data_dir, exist_ok=True)
                    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                        f.write(key)
                except OSError:
                    pass
        self.ser = URLSafeTimedSerializer(key, salt="ping-sessie")
        self.fails = {}
        self.code_fails = []

    def check(self, user, password):
        a = hmac.compare_digest(_sha(user), self.user_hash)
        b = hmac.compare_digest(_sha(password), self.pass_hash)
        return a and b

    def token(self):
        return self.ser.dumps({"u": self.user})

    def valid(self, token):
        if not token:
            return False
        try:
            return self.ser.loads(token, max_age=SESSION_SECONDS).get("u") == self.user
        except BadSignature:
            return False

    # Foute pogingen afremmen: 5 fouten, dan 60 seconden wachten (per adres)
    def blocked_for(self, ip, now=None):
        now = now or time.time()
        n, until = self.fails.get(ip, (0, 0))
        return int(until - now) + 1 if until > now else 0

    def fail(self, ip, now=None):
        now = now or time.time()
        n, until = self.fails.get(ip, (0, 0))
        n += 1
        self.fails[ip] = (0, now + 60) if n >= 5 else (n, until)
        if len(self.fails) > 500:
            self.fails.clear()

    # Een code heeft maar 6 cijfers, dus foute codes tellen ook mee over alle adressen samen
    def codes_blocked(self, now=None):
        now = now or time.time()
        self.code_fails = [t for t in self.code_fails if now - t < CODE_WINDOW]
        return len(self.code_fails) >= CODE_TRIES

    def code_fail(self, ip, now=None):
        self.code_fails.append(now or time.time())
        self.fail(ip, now)

    def ok(self, ip):
        self.fails.pop(ip, None)
