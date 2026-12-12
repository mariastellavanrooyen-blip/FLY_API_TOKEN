"""Command line: python -m leadengine.cli <command>

  create-user   create (or reset) your login and 2FA
  backup        make an encrypted backup now and copy it to Google Drive
  restore FILE  decrypt a backup into a new database file
  rescore       recalculate every ICP score
  status        print counts and what the worker is doing
"""
import getpass
import sys

import segno

from . import auth, backup, db, scoring


def create_user():
    username = input("Username: ").strip()
    pw = getpass.getpass("Password (12+ characters): ")
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    with db.session() as conn:
        uri = auth.create_user(conn, username, pw)
        db.audit(conn, "cli", "user_created", username)
    print("\nScan this QR code with Google Authenticator or Microsoft Authenticator:\n")
    segno.make(uri).terminal(compact=True)
    print("\nOr type this key into the app by hand:", uri.split("secret=")[1].split("&")[0])
    print("You will need the 6-digit code from the app every time you log in.")


def do_backup():
    r = backup.make_backup()
    print("Saved:", r["file"])
    print("Uploaded to Google Drive" if r["uploaded"] else f"Not uploaded: {r['error']}")


def do_restore(path: str):
    pw = getpass.getpass("Backup passphrase: ")
    target = path.replace(".db.gz.enc", "-restored.db")
    backup.restore(path, pw, target)
    print("Restored to", target)
    print("To use it: stop the services, replace data/leads.db with this file, start them again.")


def rescore():
    with db.session() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM leads")]
        for i in ids:
            scoring.rescore(conn, i)
    print(f"Rescored {len(ids)} leads")


def status():
    with db.session() as conn:
        ws = conn.execute("SELECT * FROM worker_status WHERE id=1").fetchone()
        n = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        print(f"Leads: {n}\nWorker heartbeat: {ws['heartbeat']}\nDoing: {ws['current']}\nLast backup: {ws['last_backup']}")


def main(argv=None):
    argv = argv or sys.argv[1:]
    cmds = {"create-user": create_user, "backup": do_backup, "rescore": rescore, "status": status}
    if argv[:1] == ["restore"] and len(argv) == 2:
        return do_restore(argv[1])
    if not argv or argv[0] not in cmds:
        sys.exit(__doc__)
    cmds[argv[0]]()


if __name__ == "__main__":
    main()
