"""Test helpers: credentials made up for each test run, so no fixed username or password lives in the code."""

import frappe

USERNAME = f"test-{frappe.generate_hash(length=8)}"
PASSWORD = frappe.generate_hash(length=24)
