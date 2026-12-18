"""Command line: python -m leadengine.cli <command>

  create-user   create (or reset) your login and 2FA
  backup        make an encrypted backup now and copy it to Google Drive
  restore FILE  decrypt a backup into a new database file
  rescore       recalculate every ICP score
  status        print counts and what the worker is doing
  unlock        clear login lockouts and show the saved usernames
  digest        send the daily email of top new leads now
  digest-test   send a test copy (doesn't change what the next daily email covers)
  digest-preview FILE   write the email as an HTML file instead of sending it
"""
import getpass
import os
import sys

import segno

from . import auth, backup, config, db, digest, scoring


def create_user():
    username = input("Username: ").strip()
    pw = getpass.getpass("Password (12+ characters): ")
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    with db.session() as conn:
        uri = auth.create_user(conn, username, pw)
        db.audit(conn, "cli", "user_created", username)
    print("\nScan this QR code with Google Authenticator or Microsoft Authenticator:\n")
    qr = segno.make(uri)
    if os.name == "nt":  # Windows terminals often can't draw it: show it as a picture instead
        png = config.DATA_DIR / "login-qr.png"
        qr.save(str(png), scale=8, border=2)
        os.startfile(png)  # opens in the Photos app
        print("(The QR code has opened in a picture window.)")
    else:
        qr.terminal(compact=True)
    print("\nOr type this key into the app by hand:", uri.split("secret=")[1].split("&")[0])
    print("You will need the 6-digit code from the app every time you log in.")
    if os.name == "nt":
        input("\nPress Enter once your phone shows Seamwise codes (the QR picture is then deleted)... ")
        png.unlink(missing_ok=True)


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


def unlock():
    with db.session() as conn:
        db.init(conn)
        conn.execute("DELETE FROM login_attempts")
        conn.commit()
        names = [r["username"] for r in conn.execute("SELECT username FROM users ORDER BY id")]
    print("Login lockouts cleared.")
    if names:
        print("Saved username(s):", ", ".join(f'"{n}"' for n in names))
        print("Capitals and spaces don't matter when you log in.")
    else:
        print("No login exists yet: run create-user.")


def send_digest(test=False):
    r = digest.run(test=test)
    print("Sent" if r["sent"] else f"Not sent: {r['reason']}", {k: v for k, v in r.items() if k != "sent"})
    if not r["sent"] and "missing" in r.get("reason", ""):
        sys.exit(1)


def preview_digest(path: str):
    with db.session() as conn:
        open(path, "w").write(digest.render_html(digest.gather(conn)))
    print("Wrote", path)


def main(argv=None):
    argv = argv or sys.argv[1:]
    cmds = {"create-user": create_user, "backup": do_backup, "rescore": rescore, "status": status,
            "unlock": unlock}
    if argv[:1] == ["digest-preview"] and len(argv) == 2:
        return preview_digest(argv[1])
    if argv[:1] in (["digest"], ["digest-test"]):
        return send_digest(test=argv[0] == "digest-test")
    if argv[:1] == ["restore"] and len(argv) == 2:
        return do_restore(argv[1])
    if not argv or argv[0] not in cmds:
        sys.exit(__doc__)
    cmds[argv[0]]()


if __name__ == "__main__":
    main()
