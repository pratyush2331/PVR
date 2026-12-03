import { test, expect } from "@playwright/test";

test("compliance reviewer investigates a disputed property match and inspects evaluation evidence", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Username", { exact: true }).fill("compliance");
  await page
    .getByLabel("Password", { exact: true })
    .fill("Browser-fixture-only");
  await page.getByRole("button", { name: "Sign in to workspace" }).click();
  await page.getByRole("link", { name: "Rejection Queue" }).click();
  await page
    .getByRole("row")
    .filter({ hasText: "RC-PROPERTY" })
    .getByRole("link")
    .first()
    .click();
  await expect(page.getByText("MISMATCH", { exact: true })).toBeVisible();
  await page.getByLabel("Reviewer action").selectOption("Override");
  await page
    .getByLabel("Decision reason")
    .fill("Reviewed the original premises record for this synthetic dispute.");
  await page.getByRole("button", { name: "Record override" }).click();
  await expect(page.locator(".title .badge")).toHaveText("Approved");
  await expect(page.getByText("RC-PROPERTY", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Accuracy and Benchmarks" }).click();
  await expect(
    page.getByRole("heading", { name: "Benchmark results" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Audit Trail" }).click();
  await expect(
    page.getByText("Override", { exact: false }).first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "Categories and Schemas" }).click();
  await expect(
    page.getByRole("heading", { name: "Validation settings" }),
  ).toBeVisible();
});
