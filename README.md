# 🔢 Module 13 – JWT Authentication, Front-End Integration, and CI/CD

## 🛠️ Project Overview

This project is a web application built with FastAPI that implements user registration and login using JSON Web Token (JWT) authentication. It includes a front-end interface, automated end-to-end (E2E) testing with Playwright, and a CI/CD pipeline using GitHub Actions.

## 🖥️ Technologies Used

- Python 3.11
- FastAPI
- SQLAlchemy
- PostgreSQL
- Pydantic
- JWT Authentication
- Password Hashing
- HTML, CSS, and JavaScript
- Playwright
- Pytest
- Docker and Docker Compose
- GitHub Actions
- Docker Hub

## 🤖 Running the Application

### 1. Clone the Repository

Clone the repository and navigate to the project directory:

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd module13_is601
```

### 2. Build and Start the Application

Build the Docker containers and start the application:

```bash
docker compose up --build -d
```

Check that the containers are running:

```bash
docker compose ps
```

### 3. Access the Application

Open your browser and navigate to:

http://localhost:8000

The FastAPI interactive API documentation is available at:

http://localhost:8000/docs

### 4. Stop the Application

To stop the containers, run:

```bash
docker compose down
```

## 🔐 JWT Authentication

The application implements JWT-based authentication with user registration and login functionality.

Features include:

- User registration with validated input.
- Password hashing before passwords are stored in the database.
- User login with password verification.
- JWT generation after successful authentication.
- Pydantic schemas for request validation.
- Client-side validation for registration and login forms.
- JWT token handling for authenticated requests.

## 📝 Running Playwright E2E Tests

Playwright is used to automate browser-based end-to-end testing of the application.

Make sure the Docker containers are running before executing the tests.

Run all E2E tests:

```bash
docker compose exec web pytest tests/e2e -v
```

Run the complete test suite:

```bash
docker compose exec web pytest
```

The E2E tests verify application functionality, including:

- User registration.
- User login.
- Form validation.
- Invalid registration and login attempts.
- Appropriate success and error messages.

## ⚙️ GitHub Actions CI/CD

GitHub Actions automates the project's testing and Docker deployment workflow.

The workflow:

1. Checks out the repository.
2. Builds the application environment.
3. Runs automated tests, including Playwright E2E tests.
4. Builds the Docker image.
5. Pushes the image to Docker Hub after successful testing.

To view workflow results, navigate to the Actions tab in the GitHub repository.

## 🐳 Docker Hub Repository

[Docker Hub Repository Link](https://hub.docker.com/repository/docker/mab263/module13_is601/)

## 🗂️ Git Project Repository

[GitHub Repository Link](https://github.com/mab263/module13_is601)