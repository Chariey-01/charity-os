import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";

import { App } from "../../app/App";
import { mockApi } from "../../test/mockApi";

test("a Sunday outing is an editable draft until saved", async () => {
  window.location.hash = "#/meals";
  const api = mockApi({ "/schedule-entries": [] });
  render(<App />);
  fireEvent.click(await screen.findByText("Plan an outing"));
  fireEvent.change(screen.getByLabelText("Activity"), { target: { value: "Coffee" } });
  fireEvent.change(screen.getByLabelText("Budget (KSh)"), { target: { value: "400" } });
  fireEvent.click(screen.getByText("Choose time"));
  const form = within(await screen.findByRole("dialog", { name: "Quick add" }));
  expect(form.getByLabelText("Date")).toHaveValue("2026-11-29");
  expect(form.getByLabelText("Title")).toHaveValue("Coffee");
  expect(form.getByLabelText("Notes")).toHaveValue("Budget · KSh 400");
  expect(api.writes()).toHaveLength(0);
});
