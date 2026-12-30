from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from config import PRIVATE_KEY_PATH, PUBLIC_KEY_PATH


def generate_keys(
    private_key_path=PRIVATE_KEY_PATH,
    public_key_path=PUBLIC_KEY_PATH,
    overwrite=False,
):
    private_path = Path(private_key_path)
    public_path = Path(public_key_path)
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)

    if not overwrite and (private_path.exists() or public_path.exists()):
        raise FileExistsError(
            "Las llaves ya existen. Elimínelas manualmente si desea generar un nuevo par."
        )

    # RSA de 2048 bits con exponente público estándar 65537.
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    public_key = private_key.public_key()

    private_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )

    # En sistemas POSIX restringe lectura/escritura al dueño del archivo.
    private_path.chmod(0o600)
    return private_path, public_path


if __name__ == "__main__":
    priv, pub = generate_keys()
    print(f"Llave privada creada en: {priv}")
    print(f"Llave pública creada en: {pub}")
