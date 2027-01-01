import sqlite3
from contextlib import closing
from pathlib import Path
import pytest
from core.runtime.profiles import ProfileStore
from core.runtime.backup import BackupService, BackupError


def test_profile_store_default_create_unique_delete(tmp_path):
    store=ProfileStore(tmp_path/'profiles.db')
    assert store.exists('default')
    profile=store.create('Trabajo')
    assert store.exists(profile['id'])
    with pytest.raises(ValueError): store.create('trabajo')
    with pytest.raises(ValueError): store.delete('default')
    assert store.delete(profile['id']) is True
    assert not store.exists(profile['id'])
    store.close()


def test_backup_create_and_verify_hashes(tmp_path):
    data=tmp_path/'data'; data.mkdir()
    db=data/'memory.db'
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute('CREATE TABLE notes(value TEXT)'); conn.execute('INSERT INTO notes VALUES(?)',('hello',))
    service=BackupService(data,tmp_path/'backups',db_paths=['memory.db'])
    created=service.create()
    assert Path(created['path']).is_file()
    checked=service.verify(created['path'])
    assert checked['valid'] is True and checked['files']['memory.db'] is True
    assert service.list()[0]['name']==created['name']


def test_backup_detects_corruption(tmp_path):
    data=tmp_path/'data'; data.mkdir()
    with closing(sqlite3.connect(data/'x.db')) as conn, conn: conn.execute('CREATE TABLE t(x)')
    service=BackupService(data,tmp_path/'backups',db_paths=['x.db'])
    created=service.create()
    import zipfile
    archive=Path(created['path'])
    with pytest.warns(UserWarning, match="Duplicate name"):
        with zipfile.ZipFile(archive,'a') as zf: zf.writestr('data/x.db',b'altered')
    with pytest.raises(BackupError): service.verify(archive)


def test_backup_rejects_symlink_source(tmp_path):
    data = tmp_path / "data"; data.mkdir()
    outside = tmp_path / "outside.db"
    with closing(sqlite3.connect(outside)) as conn, conn: conn.execute("CREATE TABLE t(x)")
    link = data / "linked.db"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("El entorno no permite crear enlaces simbólicos")
    service = BackupService(data, tmp_path / "backups", db_paths=["linked.db"])
    with pytest.raises(BackupError, match="simbólicos"):
        service.create()


def test_backup_verify_rejects_symlink_archive(tmp_path):
    data = tmp_path / "data"; data.mkdir()
    with closing(sqlite3.connect(data / "x.db")) as conn, conn: conn.execute("CREATE TABLE t(x)")
    backup_dir = tmp_path / "backups"
    service = BackupService(data, backup_dir, db_paths=["x.db"])
    created = service.create()
    alias = backup_dir / "alias.zip"
    try:
        alias.symlink_to(Path(created["path"]))
    except (OSError, NotImplementedError):
        pytest.skip("El entorno no permite crear enlaces simbólicos")
    with pytest.raises(BackupError, match="simbólicos"):
        service.verify(alias)


def test_new_backup_key_is_kept_outside_archive_and_manifest_is_authenticated(tmp_path):
    import json, zipfile
    data = tmp_path / 'data'; data.mkdir()
    with closing(sqlite3.connect(data / 'x.db')) as conn, conn: conn.execute('CREATE TABLE t(value TEXT)')
    service = BackupService(data, tmp_path / 'backups', db_paths=['x.db'])
    created = service.create()
    archive = Path(created['path'])
    with zipfile.ZipFile(archive) as zf:
        assert 'backup-signing.key' not in zf.namelist()
        assert service.verify(archive)['authenticated'] is True
    assert (data / 'backup-signing.key').stat().st_size == 32
