import { test, expect } from "@playwright/test";
test("manager submits a certificate and inspects all four gates from the control tower", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByLabel("Username", { exact: true }).fill("manager");
  await page
    .getByLabel("Password", { exact: true })
    .fill("Browser-fixture-only");
  await page.getByRole("button", { name: "Sign in to workspace" }).click();
  await expect(
    page.getByRole("heading", { name: "Compliance Control Tower" }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Upload Certificate", exact: true })
    .first()
    .click();
  await page.getByLabel("Cinema property").selectOption("DEL-04");
  await page.getByLabel("Compliance category").selectOption("FIRE_SAFETY");
  const pdf = await request.get("/api/v1/test-fixture");
  await page
    .locator("input[type=file]")
    .setInputFiles({
      name: "capital.pdf",
      mimeType: "application/pdf",
      buffer: await pdf.body(),
    });
  await page.getByLabel("Synthetic demonstration document").check();
  await page.getByRole("button", { name: "Submit for verification" }).click();
  await expect(page).toHaveURL(/\/case\/CC-/);
  await expect(page.locator(".gate-strip .badge")).toHaveText([
    "Pass",
    "Pass",
    "Pass",
    "Pass",
  ]);
  await expect(page.getByText("DEMO-UPLOAD", { exact: true })).toBeVisible();
  await expect(page.getByText("MATCH", { exact: true })).toBeVisible();
  await page.screenshot({
    path: test.info().outputPath("workbench.png"),
    fullPage: true,
  });
  const path = new URL(page.url()).pathname;
  await page.getByRole("link", { name: "Control Tower", exact: true }).click();
  await expect(
    page.getByRole("link", { name: "Capital Arcade", exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: test.info().outputPath("control-tower.png"),
    fullPage: true,
  });
  await page.getByRole("link", { name: "Capital Arcade", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(path));
  await expect(page.getByTitle("Original certificate")).toBeVisible();
});
