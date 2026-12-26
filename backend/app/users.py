"""Manage accounts from the command line.

    python -m app.users list
    python -m app.users add someone@example.org "Full Name" reviewer
    python -m app.users remove reviewer@demo.local
"""
import getpass
import sys

from . import auth, db


def main(args: list[str]) -> int:
    db.init()
    if args[:1] == ["list"]:
        for u in db.all_("SELECT email,name,role FROM users ORDER BY email"):
            print(f"{u['email']:<32}{u['role']:<10}{u['name']}")
    elif args[:1] == ["add"] and len(args) == 4 and args[3] in auth.ROLES:
        password = getpass.getpass("Password (10 characters or more): ")
        if len(password) < 10:
            print("The password is too short.")
            return 1
        db.run("INSERT INTO users(email,name,role,password) VALUES(?,?,?,?) ON CONFLICT(email) DO UPDATE SET name=excluded.name, role=excluded.role, password=excluded.password",
               args[1].strip().lower(), args[2], args[3], auth.hash_password(password))
        print("Saved.")
    elif args[:1] == ["remove"] and len(args) == 2:
        db.run("DELETE FROM users WHERE email=?", args[1].strip().lower())
        print("Removed.")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
