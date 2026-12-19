"""Helpers for Playwright checks against a disposable local app."""
from uuid import uuid4
from playwright.sync_api import expect


def sign_up(page, quiz_done=True):
    form = page.locator("dialog.account form")
    expect(form).to_be_visible()
    name = uuid4().hex[:12]
    email = name + "@example.invalid"
    password = uuid4().hex
    form.locator("[name=email]").fill(email)
    form.locator("[name=username]").fill(name)
    form.locator("[name=password]").fill(password)
    form.locator("button.primary").click()
    expect(page.locator(".profile-banner" if quiz_done else "dialog.quiz")).to_be_visible()
    return email, password
