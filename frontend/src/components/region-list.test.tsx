import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { RegionList } from "./region-list";

afterEach(cleanup);

test("links every region to its tournaments", () => {
  render(
    <RegionList
      regions={[
        { code: "seoul", name: "서울특별시", short_name: "서울" },
        { code: "jeju", name: "제주특별자치도", short_name: "제주" },
      ]}
    />,
  );
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  const jeju = screen.getByRole("link", { name: "제주특별자치도 대회" });
  expect(jeju.textContent).toBe("제주");
  expect(jeju.getAttribute("href")).toBe("/tournaments?region=jeju");
});

test("tells an outage apart from an empty list", () => {
  const { rerender } = render(<RegionList regions={null} />);
  expect(screen.getByRole("alert").textContent).toContain("불러오지 못했어요");

  rerender(<RegionList regions={[]} />);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByText("아직 등록된 지역이 없어요.")).toBeTruthy();
});
