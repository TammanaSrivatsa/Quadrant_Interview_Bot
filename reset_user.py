"""
User Management & Password Reset Utility
=========================================
Run this tool directly in your terminal to inspect existing database accounts,
reset passwords, or create new candidate/HR accounts.

Usage:
    python reset_user.py
    python reset_user.py --list
    python reset_user.py --reset <email> <new_password>
    python reset_user.py --create-candidate <email> <password> <name>
    python reset_user.py --create-hr <email> <password> <company_name>
"""

import sys
import argparse
from sqlalchemy import func
from database import SessionLocal
from models import Candidate, HR
from auth import hash_password, verify_password
from routes.common import ensure_candidate_profile


def list_users(db):
    candidates = db.query(Candidate).all()
    hr_users = db.query(HR).all()

    print("\n" + "=" * 60)
    print(f"  CANDIDATE ACCOUNTS ({len(candidates)} total)")
    print("=" * 60)
    if not candidates:
        print("  (No candidate accounts registered in database)")
    for i, c in enumerate(candidates, 1):
        hash_type = "empty"
        if c.password:
            if c.password.startswith("$2b$") or c.password.startswith("$2a$"):
                hash_type = "bcrypt"
            elif c.password.startswith("$bcrypt-sha256$"):
                hash_type = "bcrypt_sha256"
            else:
                hash_type = f"custom/legacy ({c.password[:10]}...)"
        print(f"  [{i}] ID: {c.id} | Email: {c.email} | Name: {c.name} | Hash: {hash_type}")

    print("\n" + "=" * 60)
    print(f"  HR / RECRUITER ACCOUNTS ({len(hr_users)} total)")
    print("=" * 60)
    if not hr_users:
        print("  (No HR accounts registered in database)")
    for i, h in enumerate(hr_users, 1):
        hash_type = "empty"
        if h.password:
            if h.password.startswith("$2b$") or h.password.startswith("$2a$"):
                hash_type = "bcrypt"
            elif h.password.startswith("$bcrypt-sha256$"):
                hash_type = "bcrypt_sha256"
            else:
                hash_type = f"custom/legacy ({h.password[:10]}...)"
        print(f"  [{i}] ID: {h.id} | Email: {h.email} | Company: {h.company_name} | Hash: {hash_type}")
    print("=" * 60 + "\n")


def reset_password(db, email: str, new_password: str):
    clean_email = email.strip().lower()
    candidate = db.query(Candidate).filter(func.lower(Candidate.email) == clean_email).first()
    hr_user = db.query(HR).filter(func.lower(HR.email) == clean_email).first()

    if not candidate and not hr_user:
        print(f"\n[ERROR] No account found with email: {email}")
        print("Use --list to view all registered emails or --create-candidate / --create-hr to add one.\n")
        return False

    hashed = hash_password(new_password)
    if candidate:
        candidate.password = hashed
        db.commit()
        print(f"\n[SUCCESS] Password updated for Candidate: {candidate.email}")

    if hr_user:
        hr_user.password = hashed
        db.commit()
        print(f"\n[SUCCESS] Password updated for HR: {hr_user.email}")

    print(f"New password: {new_password}\n")
    return True


def create_candidate(db, email: str, password: str, name: str):
    clean_email = email.strip().lower()
    existing = db.query(Candidate).filter(func.lower(Candidate.email) == clean_email).first()
    if existing:
        print(f"\n[ERROR] Candidate with email {clean_email} already exists!")
        return False

    user = Candidate(
        name=name,
        email=clean_email,
        password=hash_password(password),
        gender="prefer_not_to_say",
    )
    ensure_candidate_profile(user, db)
    db.add(user)
    db.commit()
    db.refresh(user)
    print(f"\n[SUCCESS] Created Candidate account: {clean_email} (ID: {user.id})\n")
    return True


def create_hr(db, email: str, password: str, company_name: str):
    clean_email = email.strip().lower()
    existing = db.query(HR).filter(func.lower(HR.email) == clean_email).first()
    if existing:
        print(f"\n[ERROR] HR account with email {clean_email} already exists!")
        return False

    user = HR(
        company_name=company_name,
        email=clean_email,
        password=hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    print(f"\n[SUCCESS] Created HR account: {clean_email} (ID: {user.id})\n")
    return True


def main():
    parser = argparse.ArgumentParser(description="AI Platform User & Password Management")
    parser.add_argument("--list", action="store_true", help="List all candidate and HR accounts")
    parser.add_argument("--reset", nargs=2, metavar=("EMAIL", "NEW_PASSWORD"), help="Reset user password")
    parser.add_argument("--create-candidate", nargs=3, metavar=("EMAIL", "PASSWORD", "NAME"), help="Create new candidate")
    parser.add_argument("--create-hr", nargs=3, metavar=("EMAIL", "PASSWORD", "COMPANY"), help="Create new HR user")

    args = parser.parse_args()
    db = SessionLocal()

    try:
        if args.list:
            list_users(db)
        elif args.reset:
            reset_password(db, args.reset[0], args.reset[1])
        elif args.create_candidate:
            create_candidate(db, args.create_candidate[0], args.create_candidate[1], args.create_candidate[2])
        elif args.create_hr:
            create_hr(db, args.create_hr[0], args.create_hr[1], args.create_hr[2])
        else:
            list_users(db)
            print("Options:")
            print("  1) Reset an existing password")
            print("  2) Create a new Candidate account")
            print("  3) Create a new HR account")
            print("  4) Exit")
            try:
                choice = input("\nEnter choice [1-4]: ").strip()
                if choice == "1":
                    email = input("Enter email to reset: ").strip()
                    new_pw = input("Enter new password: ").strip()
                    reset_password(db, email, new_pw)
                elif choice == "2":
                    email = input("Enter candidate email: ").strip()
                    pw = input("Enter candidate password: ").strip()
                    name = input("Enter candidate name: ").strip()
                    create_candidate(db, email, pw, name)
                elif choice == "3":
                    email = input("Enter HR email: ").strip()
                    pw = input("Enter HR password: ").strip()
                    comp = input("Enter company name: ").strip()
                    create_hr(db, email, pw, comp)
                else:
                    print("Exiting.")
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
