### H2 – Twelve-Factor App: Factor V (Build, Release, Run)

Our project follows Factor V by using GitHub Actions to test the application and build separate API and UI Docker images, tagged with the Git commit SHA for traceability. Docker Compose then runs the API and UI as separate services, keeping the build and runtime environments consistent.
