"""Retained real-browser walkthrough for visual validation after app completion."""

import argparse
import json
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import Page, expect, sync_playwright

from claims.ui import app

ROOT = Path(__file__).resolve().parents[1]


class Walkthrough:
    def __init__(self, page: Page, output: Path, pause: float) -> None:
        self.page = page
        self.output = output
        self.pause = pause
        self.step = 0
        self.active_tab = "Overview"

    def explain(self, title: str, detail: str) -> None:
        self.step += 1
        print(f"{self.step:02d}. {title}: {detail}", flush=True)
        self.page.evaluate(
            """({title, detail}) => {
                let note = document.getElementById('walkthrough-caption');
                if (!note) {
                    note = document.createElement('aside');
                    note.id = 'walkthrough-caption';
                    Object.assign(note.style, {
                        position: 'fixed', bottom: '12px', right: '24px',
                        maxWidth: '650px', padding: '16px 24px', zIndex: '999999',
                        background: '#134e4a', color: 'white', borderRadius: '12px',
                        font: '16px/1.5 sans-serif', pointerEvents: 'none',
                        boxShadow: '0 4px 20px #0003'
                    });
                    document.body.appendChild(note);
                }
                note.replaceChildren();
                const heading = document.createElement('strong');
                heading.textContent = title;
                const description = document.createElement('div');
                description.textContent = detail;
                note.append(heading, description);
            }""",
            {"title": f"Step {self.step}: {title}", "detail": detail},
        )
        self.page.screenshot(path=self.output / f"{self.step:02d}.png")
        self.page.wait_for_timeout(self.pause * 1000)

    def tab(self, name: str) -> None:
        self.page.get_by_role("tab", name=name, exact=True).click()
        self.active_tab = name

    def expand(self, name: str) -> None:
        summary = self.page.locator("summary").filter(has_text=name)
        if not summary.evaluate("(element) => element.parentElement.open"):
            summary.click()

    def choose(self, label: str, value: str) -> None:
        field = self.page.get_by_role("combobox", name=label, exact=True)
        if field.input_value() == value:
            return
        in_form = field.locator("xpath=ancestor::div[@data-testid='stForm']").count() > 0
        if not in_form:
            self.arm_rerun()
        # Streamlit closes popovers on scroll; scroll before opening an off-screen selectbox.
        field.scroll_into_view_if_needed()
        field.press("ArrowDown")
        expect(field).to_have_attribute("aria-expanded", "true")
        self.page.get_by_role("option", name=value, exact=True).click()
        if not in_form:
            self.wait_rerun()

    def arm_rerun(self) -> None:
        self.page.evaluate(
            """() => {
                window.walkthroughReady = false;
                const app = document.querySelector('[data-testid="stApp"]');
                let started = false;
                const observer = new MutationObserver(records => {
                    started ||= records.some(r => r.oldValue === 'running')
                        || app.getAttribute('data-test-script-state') === 'running';
                    if (started && app.getAttribute('data-test-script-state') === 'notRunning') {
                        observer.disconnect();
                        window.walkthroughReady = true;
                    }
                });
                observer.observe(app, {attributes: true, attributeOldValue: true,
                    attributeFilter: ['data-test-script-state']});
            }"""
        )

    def wait_rerun(self) -> None:
        self.page.wait_for_function("window.walkthroughReady === true")
        expect(self.page.get_by_test_id("stApp")).to_have_attribute("data-test-script-state", "notRunning")
        expect(self.page.locator('[data-stale="true"]')).to_have_count(0)
        self.tab(self.active_tab)

    def actor(self, name: str) -> None:
        self.choose("Demo actor", name)
        staff = name.startswith(("desk", "supervisor"))
        if not staff:
            expect(self.page.locator("summary").filter(has_text="Draft request")).to_have_count(0)
        else:
            expect(self.page.locator("summary").filter(has_text="Draft request")).to_have_count(1)
        self.tab(self.active_tab)
        if not staff:
            for button in ("Approve", "Send to mock payer", "Revoke", "Reject draft"):
                expect(self.page.get_by_role("button", name=button, exact=True)).to_have_count(0)
            self.expand("Working data")
            expect(self.page.get_by_role("button", name="Reset working data", exact=True)).to_have_count(0)
            expect(
                self.page.get_by_role("checkbox", name="Discard working changes and reload mock data")
            ).to_have_count(0)
            current_tab = self.active_tab
            self.tab("Overview")
            deadline_button = self.page.get_by_role("button", name="Evaluate deadlines", exact=True)
            if name.startswith("system"):
                expect(deadline_button).to_be_enabled()
            else:
                expect(deadline_button).to_have_count(0)
            expect(self.page.locator("summary").filter(has_text="Edit case facts")).to_have_count(0)
            self.tab("Expenses")
            expect(self.page.locator("summary").filter(has_text="Add expense")).to_have_count(0)
            self.tab("Documents")
            expect(self.page.get_by_role("button", name="Register document", exact=True)).to_have_count(0)
            self.tab(current_tab)
            expect(self.page.locator("summary").filter(has_text="Create a new fictional case")).to_have_count(
                0
            )
        if name.startswith("system"):
            expect(self.page.locator("summary").filter(has_text="Record payer response")).to_have_count(0)

    def click_saved(self, button: str, message: str) -> None:
        self.arm_rerun()
        self.page.get_by_role("button", name=button, exact=True).click()
        expect(self.page.get_by_test_id("stAlert").filter(has_text=message)).to_be_visible()
        self.wait_rerun()

    def request_types(self, *expected: str) -> None:
        self.tab("Requests")
        self.expand("Draft request")
        field = self.page.get_by_role("combobox", name="Request type", exact=True)
        if not expected:
            expect(field).to_be_disabled()
            expect(self.page.get_by_role("button", name="Create draft", exact=True)).to_have_count(0)
            return
        field.scroll_into_view_if_needed()
        field.press("ArrowDown")
        expect(self.page.get_by_role("option")).to_have_text(list(expected))
        field.press("Escape")

    def guidance(self, kind: str, text: str) -> None:
        field = self.page.get_by_role("combobox", name="Request type", exact=True)
        if field.input_value() != kind:
            self.arm_rerun()
            field.scroll_into_view_if_needed()
            field.press("ArrowDown")
            self.page.get_by_role("option", name=kind, exact=True).click()
            self.page.wait_for_function("window.walkthroughReady === true")
        expect(self.page.get_by_role("tab", name="Requests", exact=True)).to_have_attribute(
            "aria-selected", "true"
        )
        expect(self.page.get_by_test_id("stAlert").filter(has_text=text)).to_be_visible()

    def draft(self, kind: str, request_id: str) -> None:
        self.tab("Requests")
        self.expand("Draft request")
        self.choose("Claim", "MAIN")
        self.choose("Request type", kind)
        self.page.get_by_role("textbox", name="Amount (INR, optional)", exact=True).fill("")
        self.page.get_by_role("textbox", name="Note", exact=True).fill(f"Fictional {kind} walkthrough")
        self.click_saved("Create draft", f"Draft saved. {request_id}")
        self.request_types()
        expect(self.page.get_by_test_id("stAlert").filter(has_text=f"{request_id} is Draft")).to_be_visible()
        self.choose("Review request", request_id)
        expect(self.page.get_by_role("button", name="Approve", exact=True)).to_be_enabled()

    def send_and_reply(self, outcome: str) -> None:
        self.click_saved("Approve", "Approve saved. APPROVED")
        self.explain("Staff approval", "The exact draft is approved. Sending is a separate action.")
        self.click_saved("Send to mock payer", "Send saved. SENT")
        self.request_types()
        self.explain("Awaiting payer", "The request is sent locally. No real insurer is contacted.")
        self.actor("payer / Mock payer")
        response_type = "SETTLED" if outcome == "SETTLED" else "APPROVED"
        self.record_response(response_type, "100000", f"WALK-{self.step + 1}")
        self.explain("Payer response", f"The user records the fictional payer's {outcome} response.")
        self.actor("desk / Desk staff")

    def record_response(self, response_type: str, amount: str, reference: str) -> None:
        self.expand("Record payer response")
        self.page.get_by_role("textbox", name="Unique payer reference", exact=True).fill(reference)
        self.choose("Response type", response_type)
        if amount:
            self.page.get_by_role("textbox", name="Response amount (INR, optional)", exact=True).fill(amount)
        self.click_saved("Record response", "Receive saved.")

    def run(self, guardrails: bool) -> None:
        expect(self.page.get_by_role("heading", name="CASE-0001", exact=True)).to_be_visible()
        self.explain("Meet the case", "Surya at Agar Hospital. Planned cashless admission: INR 1,00,000.")
        self.tab("Requests")
        self.expand("Draft request")
        self.request_types("PREAUTH")
        self.guidance("PREAUTH", "Initial cashless authorisation")
        if guardrails:
            self.page.get_by_role("textbox", name="Amount (INR, optional)", exact=True).fill("1.001")
            self.click_saved("Create draft", "at most two decimal places")
            self.explain("Invalid amount", "INR 1.001 is refused. Use at most two decimal places.")
            self.page.get_by_role("textbox", name="Amount (INR, optional)", exact=True).fill("")

        self.draft("PREAUTH", "REQ-0001")
        expect(self.page.get_by_role("button", name="Send to mock payer", exact=True)).to_be_disabled()
        self.explain(
            "Pre-authorisation draft", "Send is disabled until a staff member approves this request."
        )

        if guardrails:
            self.actor("payer / Mock payer")
            self.explain(
                "Payer actions", "Hospital actions are hidden. A user manually records the payer response."
            )
            self.actor("system / System")
            self.explain(
                "System actions", "Only deadline evaluation is available; request actions are hidden."
            )
            self.actor("supervisor / Supervisor")
            expect(self.page.get_by_role("button", name="Approve", exact=True)).to_be_enabled()
            self.click_saved("Approve", "Approve saved. APPROVED")
            self.expand("Edit request")
            self.page.get_by_role("textbox", name="Replacement note", exact=True).fill(
                "Supervisor clarified the planned admission estimate."
            )
            self.click_saved("Save revised draft", "Edit request saved. 2")
            expect(self.page.get_by_role("button", name="Send to mock payer", exact=True)).to_be_disabled()
            self.explain("Editing cancels approval", "The revised draft must be reviewed and approved again.")
            self.actor("desk / Desk staff")

        self.send_and_reply("PREAUTH_APPROVED")
        self.request_types("ENHANCEMENT")
        self.guidance("ENHANCEMENT", "Revised cashless authorisation")
        expect(
            self.page.get_by_test_id("stAlert").filter(has_text="DISCHARGE_AUTH: Discharge date is required.")
        ).to_be_visible()
        expect(
            self.page.get_by_test_id("stAlert").filter(has_text="revised total amount, not just the extra")
        ).to_be_visible()
        self.choose("Clock", "Custom IST")
        day = self.page.get_by_role("spinbutton", name="day, Action date (IST)", exact=True)
        expect(day).to_have_attribute("aria-valuenow", "10")
        day.press("ArrowUp")
        day.press("ArrowUp")
        self.page.get_by_role("heading", name="Workspace", exact=True).click()
        expect(self.page.get_by_text("Action time:", exact=False)).to_contain_text("12 Mar 2026")
        hour = self.page.get_by_role("spinbutton", name="hour, Action time (IST)", exact=True)
        expect(hour).to_have_attribute("aria-valuenow", "8")
        hour.press("ArrowUp")
        hour.press("ArrowUp")
        self.page.get_by_role("heading", name="Workspace", exact=True).click()
        expect(self.page.get_by_text("Action time:", exact=False)).to_contain_text("12 Mar 2026, 10:30")
        self.tab("Overview")
        self.expand("Edit case facts / record discharge")
        facts = self.page.locator('[data-testid="stExpander"]').filter(
            has=self.page.locator("summary").filter(has_text="Edit case facts / record discharge")
        )
        facts.get_by_role("textbox", name="Discharged at (IST)", exact=True).fill("2026-03-12 10:00:00")
        self.click_saved("Save facts", "Update facts saved.")
        self.explain(
            "Record discharge", "Action clock: 12 March, 10:30 IST. Discharge: 10:00 IST. Storage is UTC."
        )

        self.request_types("ENHANCEMENT", "DISCHARGE_AUTH")
        self.guidance("DISCHARGE_AUTH", "Final cashless authorisation")
        self.guidance("ENHANCEMENT", "Revised cashless authorisation")
        self.guidance("DISCHARGE_AUTH", "Final cashless authorisation")
        self.draft("DISCHARGE_AUTH", "REQ-0002")
        self.explain(
            "Discharge authorisation", "Ask the payer to approve discharge, still using a fresh approval."
        )
        self.send_and_reply("FINAL_APPROVED")
        self.request_types("CLAIM_SUBMISSION")
        self.guidance("CLAIM_SUBMISSION", "Final claim for settlement")
        self.draft("CLAIM_SUBMISSION", "REQ-0003")
        self.explain("Final claim", "Submit the final INR 1,00,000 claim after discharge authorisation.")
        self.send_and_reply("SETTLED")

        self.tab("Overview")
        self.expand("Close or convert a claim")
        self.choose("Target claim", "MAIN")
        self.choose("Claim action", "Close")
        self.page.get_by_role("textbox", name="Claim action reason", exact=True).fill(
            "Staff reviewed the fictional INR 1,00,000 settlement."
        )
        self.click_saved("Apply claim action", "Close saved. CLOSED")
        expect(
            self.page.get_by_text("Cashless  /  Closed  /  All times shown in IST", exact=True)
        ).to_be_visible()
        self.explain("Case closed", "MAIN is closed. Settlement total: INR 1,00,000. No real money moved.")
        self.request_types()
        self.tab("History")
        self.arm_rerun()
        self.page.get_by_role("button", name="Verify replay", exact=True).click()
        self.wait_rerun()
        expect(self.page.get_by_text("Replay matches saved state", exact=False)).to_be_visible()
        self.explain("Audit and replay", "Every action is recorded. Replay matches the saved case.")

    def request_guidance(self) -> None:
        self.tab("Overview")
        self.expand("Edit case facts / record discharge")
        self.choose("Hospital", "SunLife Hospital (HSP-SUNLIFE)")
        self.click_saved("Save facts", "Update facts saved.")
        self.tab("Requests")
        expect(self.page.get_by_test_id("stAlert").filter(has_text="No claim is available")).to_be_visible()
        expect(self.page.get_by_role("button", name="Create draft", exact=True)).to_have_count(0)
        self.explain(
            "Blocking case facts", "Cashless at a non-network hospital blocks drafting before submission."
        )
        self.tab("Overview")
        self.expand("Edit case facts / record discharge")
        self.choose("Hospital", "Agar Hospital (HSP-AGAR)")
        self.click_saved("Save facts", "Update facts saved.")
        self.request_types("PREAUTH")
        for case_id in ("CASE-0003", "CASE-0002"):
            self.choose("Case", case_id)
            self.request_types()
            expect(
                self.page.get_by_test_id("stAlert").filter(has_text="Review or exclude all expenses")
            ).to_be_visible()
        self.explain(
            "Missing expense review", "Reimbursement submission is hidden until all bills are reviewed."
        )
        self.tab("Expenses")
        self.expand("Review expense")
        self.page.get_by_role("radio", name="CONFIRM", exact=True).check()
        self.page.get_by_role("textbox", name="Review reason", exact=True).fill("Pharmacy bill verified.")
        self.click_saved("Save review", "Review expense saved. EXP-1")
        self.request_types()
        expect(
            self.page.get_by_test_id("stAlert").filter(has_text="Claim has no assigned expenses.")
        ).to_be_visible()
        self.choose("Claim", "PREPOST")
        self.request_types("CLAIM_SUBMISSION")
        self.guidance("CLAIM_SUBMISSION", "Final claim for settlement")
        self.choose("Claim", "MAIN")
        self.request_types()
        self.choose("Claim", "PREPOST")
        self.request_types("CLAIM_SUBMISSION")
        self.explain("Claim-specific choices", "Only PREPOST has this pharmacy bill; MAIN is still empty.")
        self.click_saved("Create draft", "Draft saved. REQ-0001")
        self.choose("Review request", "REQ-0001")
        self.click_saved("Approve", "Approve saved. APPROVED")
        self.click_saved("Send to mock payer", "Send saved. SENT")
        self.actor("payer / Mock payer")
        self.expand("Record payer response")
        self.page.get_by_role("textbox", name="Unique payer reference", exact=True).fill("GUIDE-QUERY-1")
        self.choose("Response type", "QUERY")
        self.page.get_by_role("textbox", name="Payer reason", exact=True).fill("Clarify the pharmacy bill.")
        self.click_saved("Record response", "Receive saved. CLAIM_QUERY")
        self.actor("desk / Desk staff")
        self.expand("Draft request")
        self.choose("Claim", "PREPOST")
        self.request_types("QUERY_REPLY")
        self.guidance("QUERY_REPLY", "latest query on this same claim")
        self.page.get_by_role(
            "textbox", name="Reply to payer reference (query replies only)", exact=True
        ).fill("GUIDE-QUERY-1")
        self.page.get_by_role("textbox", name="Note", exact=True).fill(
            "Pharmacy bill linked to discharge advice."
        )
        self.explain(
            "Payer query", "QUERY_REPLY is now the only option. Reference the latest query on PREPOST."
        )
        self.click_saved("Create draft", "Draft saved. REQ-0002")
        self.choose("Review request", "REQ-0002")
        self.send_and_reply("SETTLED")
        self.expand("Draft request")
        self.choose("Claim", "PREPOST")
        self.request_types()
        self.choose("Claim", "MAIN")
        self.request_types()
        self.choose("Case", "CASE-0001")
        self.request_types("PREAUTH")
        self.tab("Overview")


def wait_for_server(
    process: subprocess.Popen[bytes], url: str, log_path: Path, health: str = "/_stcore/health"
) -> None:
    until = time.monotonic() + 45
    while time.monotonic() < until:
        if process.poll() is not None:
            raise RuntimeError(f"Server exited with {process.returncode}. See {log_path}")
        try:
            with urlopen(f"{url}{health}", timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            time.sleep(0.2)
    raise TimeoutError(f"Server did not become healthy. See {log_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario", choices=("happy-path", "guardrails", "request-guidance"), default="guardrails"
    )
    parser.add_argument("--headless", action="store_true", help="Do not display the browser.")
    parser.add_argument("--slow-mo", type=int, default=500, help="Milliseconds between browser actions.")
    parser.add_argument("--pause", type=float, default=3, help="Seconds to read each on-screen caption.")
    parser.add_argument(
        "--hold", action="store_true", help="Keep browser and practice app open until Ctrl+C."
    )
    args = parser.parse_args()
    if args.slow_mo < 0 or args.pause < 0:
        parser.error("--slow-mo and --pause must be non-negative")
    output = ROOT / "artifacts" / "playwright" / datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    output.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        api_port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    api_url = f"http://127.0.0.1:{api_port}"
    log_path = output / "server.log"
    api_command = [
        sys.executable,
        "-m",
        "claims.api",
        "--port",
        str(api_port),
        "--working-dir",
        str(output / "working"),
    ]
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(Path(app.__file__)),
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
        "--theme.base=light",
        "--theme.primaryColor=#0F766E",
        "--",
        "--api-url",
        api_url,
    ]
    print(f"Practice UI: {url}\nAPI: {api_url}\nArtifacts: {output}", flush=True)
    with log_path.open("wb") as log, (output / "api.log").open("wb") as api_log:
        api = subprocess.Popen(api_command, cwd=ROOT, stdout=api_log, stderr=subprocess.STDOUT)
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_for_server(api, api_url, output / "api.log", "/health")
            wait_for_server(process, url, log_path)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=args.headless, slow_mo=args.slow_mo)
                context = browser.new_context(
                    viewport={"width": 1440, "height": 1000},
                    record_video_dir=str(output / "video"),
                    record_video_size={"width": 1440, "height": 1000},
                    locale="en-GB",
                )
                context.tracing.start(screenshots=True, snapshots=True, sources=True)
                page = context.new_page()
                page.set_default_timeout(20000)
                expect.set_options(timeout=20000)
                try:
                    page.goto(url)
                    walkthrough = Walkthrough(page, output, args.pause)
                    if args.scenario == "request-guidance":
                        walkthrough.request_guidance()
                    walkthrough.run(args.scenario == "guardrails")
                    state = json.loads((output / "working" / "database.json").read_text(encoding="utf-8"))
                    case = state["cases"]["CASE-0001"]["state"]
                    assert case["summary_status"] == "CLOSED", case["summary_status"]
                    assert case["claims"][0]["settled_paise"] == 10000000, case["claims"]
                    assert len(case["requests"]) == 3, case["requests"]
                    print("PASS: CASE-0001 closed, INR 1,00,000 settled, replay matched.", flush=True)
                    if args.hold:
                        print(
                            "Browser stays open for inspection. Press Ctrl+C to finish recording.", flush=True
                        )
                        while not page.is_closed():
                            page.wait_for_timeout(1000)
                except Exception:
                    if not page.is_closed():
                        page.screenshot(path=output / "failure.png")
                        (output / "failure.html").write_text(page.content(), encoding="utf-8")
                    print(f"Walkthrough failed. See {output}", file=sys.stderr, flush=True)
                    raise
                finally:
                    context.tracing.stop(path=output / "trace.zip")
                    context.close()
                    browser.close()
        finally:
            for child in (process, api):
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nWalkthrough stopped.")
