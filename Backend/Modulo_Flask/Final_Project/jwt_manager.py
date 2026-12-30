from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

from config import JWT_TOKEN_DURATION_MINUTES, PRIVATE_KEY_PATH, PUBLIC_KEY_PATH


class JWT_Manager:
    def __init__(
        self,
        private_key_path=PRIVATE_KEY_PATH,
        public_key_path=PUBLIC_KEY_PATH,
        token_duration_minutes=JWT_TOKEN_DURATION_MINUTES,
    ):
        private_path = Path(private_key_path)
        public_path = Path(public_key_path)

        if not private_path.exists() or not public_path.exists():
            raise FileNotFoundError(
                "No se encontraron las llaves RSA (.pem). "
                "Ejecute 'python generate_keys.py' antes de iniciar el servidor."
            )

        # Leer los .pem u al inicializar para evitar I/O de disco en cada petición HTTP.
        self.private_key = private_path.read_bytes()
        self.public_key = public_path.read_bytes()
        self.algorithm = "RS256"
        self.token_duration = timedelta(minutes=token_duration_minutes)

    def encode(self, data):
        #Firmar un nuevo token agregando claims estándar 'iat' y 'exp' en UTC."""
        now = datetime.now(timezone.utc)
        payload = {
            **data,
            "iat": now,
            "exp": now + self.token_duration,
        }
        try:
            return jwt.encode(
                payload,
                self.private_key,
                algorithm=self.algorithm,
            )
        except jwt.PyJWTError as error:
            print(f"No se pudo generar el token: {error}")
            return None

    def decode(self, token):
        #Validar firma, algoritmo y expiración. Retorna el payload o None."""
        try:
            return jwt.decode(
                token,
                self.public_key,
                # Fijar algorithms impide ataques de confusión de algoritmo.
                algorithms=[self.algorithm],
                options={"require": ["iat", "exp"]},
            )
        except jwt.PyJWTError:
            return None
