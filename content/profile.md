<!--
Approved facts the "Ask about my experience" chatbot answers from
(api/profile_chat.py). The bot sees ONLY the sections retrieved from this
file, so anything not written here it will decline to answer.
Rules for editing: one topic per "## " section; facts the owner has
approved for the public site only; no dates, no salary, no CV details the
site deliberately does not show.
-->

## Current role and positioning
Rabin Avidan is an Automation Architect and Tech Lead working at ZoomInfo, based in the Tel Aviv District, Israel, and open to opportunities. Focus areas: test infrastructure, backend, and AI-assisted QA. Rabin designs test automation and the CI quality gates that make a red build explain itself.

## Team leadership
Rabin has hands-on leadership experience leading automation engineers across Israel, USA and India. Leadership practice includes QA strategy, shift-left testing, design and code reviews, KPIs, Agile/Scrum, mentoring and delivery ownership. Rabin completed ZoomInfo's Emerging Leader leadership development program. Note: the TestFlow repository is a solo personal project; it shows technical standards and quality gates, not team management.

## Education and certifications
B.Sc. in Electronic and Computer Engineering from AFEKA (Tel Aviv University branch). Certifications: ISTQB (software testing) and MCSD (ASP.NET / MVC). Course: "Build with AI: Reasoning Models for AI Agents" on LinkedIn Learning.

## Automation and testing skills
Test frameworks and techniques: Playwright, pytest, Selenium, REST Assured, JUnit and TestNG, Cucumber/BDD, Appium, the test pyramid, API testing and end-to-end testing, contract testing, chaos and performance testing.

## Programming languages
TypeScript, Python, Java, JavaScript and C#. Backend work with FastAPI, Express and Node.js.

## CI/CD and cloud
GitHub Actions, Jenkins, CI quality gates, Docker, Kubernetes (GKE), Terraform, and the GCP, AWS and Azure clouds.

## Data and diagnostics
PostgreSQL, MongoDB, Redis, Kafka, Pub/Sub, Datadog, Grafana, Prometheus, Splunk and Allure reporting.

## Generative AI experience
AI agents and agentic workflows, MCP servers, LLM workflows, RAG, LangGraph, Claude Code and GitHub Copilot. Rabin wrote about five challenges in evaluating agentic workflows at ZoomInfo: failure investigation, test generation, self-healing, agent orchestration and workflow evaluation.

## ZoomInfo: Cucumber Java to Playwright migration
A three-year automation transformation for Angular micro frontends at ZoomInfo, moving from Cucumber with Java to Playwright with mocks, which improved stability and release speed.

## ZoomInfo: shared automation infrastructure
At ZoomInfo Rabin built shared infrastructure used across automation teams: a shared logger for UI end-to-end steps and API calls that speeds up root-cause analysis, and a common backend automation library of API clients, test steps and data builders that made microservice testing more stable and faster.

## Bug-aware Playwright test management
A CI agent checks the linked Jira bug's status during the pipeline, so a test failing on a known product bug carries that context in the Allure report.

## Pytest factory fixtures
Rabin replaced hardcoded test data with dynamic, reusable pytest factory fixtures.

## TestFlow (this site)
TestFlow is an AI-assisted test case management app with real-time runs: a FastAPI monolith, the same API split into five microservices plus a gateway and worker, PostgreSQL and Redis, and a vanilla JavaScript front end. It has more than a thousand automated tests across pytest and Playwright TypeScript, about 93% code coverage and an 85% coverage floor enforced in CI.

## Layered E2E automation
In TestFlow, a Playwright and TypeScript framework where specs hold only scenarios and assertions; pages, flows, API clients and config sit underneath, and ESLint fails the build when a spec crosses a layer. A case study describes two "flaky" tests that turned out to be real product bugs.

## CI quality gates
Gates that guard the tests themselves: an Assertion Guard that blocks deleted, loosened or inverted expect() calls, a monolith/microservices contract parity test, an 85% coverage floor, lint, and a Docker Compose boot smoke test.

## AI test generation gated by evals
TestFlow generates test cases with an LLM behind an eval harness: every prompt change gets a new version and is scored against a stored baseline in CI, so a quality regression is blocked rather than shipped. Rabin also built an AI PR Steward that reads CI failures and review feedback and drives pull requests to green.

## Other portfolio projects
Agentic SOC Automation Orchestrator (TypeScript, Python, AI agents, AWS SQS, Terraform, Splunk; 320 tests). Playwright Kafka Microservices, an E2E framework for an event-driven stack (239 tests across 7 layers). StorGuard, reliability, chaos and performance testing for a 4-node MinIO cluster (190 tests). An iOS SwiftUI task manager with an Appium Java framework run on a real iPhone in CI. TradeFlow Lite, a full-stack trade-finance workflow with a state-machine review pipeline (73 tests).

## Contact
The best way to reach Rabin is LinkedIn or the contact form on this site.
