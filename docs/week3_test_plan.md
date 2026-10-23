# Week 3 Test Plan

## 1. Test Types
- **Unit Tests:** Test a single function in isolation (e.g., does the math for a line crossing work?).
- **Integration Tests:** Test two parts working together (e.g., does the backend save a zone to the database correctly?).
- **End-to-End (E2E) Tests:** Test the whole system (e.g., login -> draw a zone -> video detects a car).
- **Contract Tests:** Verify the AI worker and Backend speak the same data language.

## 2. Ownership (Who tests what)
- **AI (Abdelrahman, Baraa):** Tests detection and tracking algorithms (cvcore).
- **Analytics (Mohammed Shataa):** Tests line crossing and zone math (cvcore/analytics).
- **Backend/Database (Adel, Omar):** Tests API endpoints and database saves (backend).
- **Frontend (Adel Hagag):** Tests the UI buttons and WebSocket updates.
- **Security/QA (Mohamed Samir):** Writes auth/security tests, math geometry tests, maintains the E2E test suite, and reviews everyone's PRs.