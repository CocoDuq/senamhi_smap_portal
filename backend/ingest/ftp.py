"""Descarga binaria desde FTP/FTPS; no publica capas automáticamente."""
import fnmatch
import ftplib
import os
import ssl
import uuid
from pathlib import Path, PurePosixPath
from ..core.config import DATA


def download(pattern=None, max_bytes=2_000_000_000):
    host = os.getenv('FTP_HOST')
    if not host:
        raise ValueError('Configurar FTP_HOST en .env')
    tls = os.getenv('FTP_TLS', 'true').lower() == 'true'
    client = ftplib.FTP_TLS(context=ssl.create_default_context()) if tls else ftplib.FTP()
    destination = DATA / 'incoming' / ('ftp_' + uuid.uuid4().hex[:12])
    destination.mkdir(parents=True, exist_ok=True)
    outputs = []
    try:
        client.connect(host, int(os.getenv('FTP_PORT', '21')), timeout=60)
        client.login(os.getenv('FTP_USER') or 'anonymous', os.getenv('FTP_PASSWORD') or 'anonymous@')
        if tls:
            client.prot_p()
        client.set_pasv(True)
        client.cwd(os.getenv('FTP_REMOTE_DIR', '/'))
        for remote in sorted(client.nlst()):
            name = PurePosixPath(remote).name
            if name in ('.', '..', '') or any(c in remote for c in ('\r', '\n', '\\')):
                continue
            if not fnmatch.fnmatch(name, pattern or os.getenv('FTP_PATTERN', '*.zip')):
                continue
            target = destination / name
            temp = target.with_suffix(target.suffix + '.part')
            count = 0
            try:
                with temp.open('wb') as stream:
                    def receive(chunk):
                        nonlocal count
                        count += len(chunk)
                        if count > max_bytes:
                            raise ValueError('Archivo FTP supera el tamaño máximo permitido')
                        stream.write(chunk)
                    client.retrbinary('RETR ' + remote, receive)
                os.replace(temp, target)
                outputs.append(target)
            finally:
                temp.unlink(missing_ok=True)
    finally:
        client.close()
    return outputs
