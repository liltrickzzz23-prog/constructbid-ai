"""The older tests sign up dozens of made-up accounts from one address with short passwords. Those two limits are off for them and on in
test_harden.py. Everything else in app/harden.py stays on for every test."""
import os
os.environ.setdefault("HARDEN_SIGNUP", "0"); os.environ.setdefault("HARDEN_PASSWORD", "0")
