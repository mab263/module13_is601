/* Front-end logic for the register and login pages. */
(function () {
  "use strict";

  var TOKEN_KEY = "access_token";
  var EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  var MIN_PASSWORD_LENGTH = 8;
  var MAX_PASSWORD_BYTES = 72;
  var MESSAGE_IDS = [
    "email-error",
    "password-error",
    "confirm-password-error",
    "error-message",
    "success-message",
    "welcome-message"
  ];

  /* ---- token storage: localStorage can be unavailable, so every call is guarded ---- */

  function saveToken(token) {
    try {
      localStorage.setItem(TOKEN_KEY, token);
    } catch (error) {
      /* storage unavailable: the token is lost when the page closes */
    }
  }

  function getToken() {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch (error) {
      return null;
    }
  }

  function clearToken() {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch (error) {
      /* nothing to clear */
    }
  }

  /* ---- validation: each check returns an error message, or "" when the value is fine ---- */

  function checkEmail(value) {
    return EMAIL_PATTERN.test(value.trim()) ? "" : "Enter a valid email address.";
  }

  function checkNewPassword(value) {
    if (value.length < MIN_PASSWORD_LENGTH) {
      return "Password must be at least " + MIN_PASSWORD_LENGTH + " characters.";
    }
    if (new TextEncoder().encode(value).length > MAX_PASSWORD_BYTES) {
      return "Password must be at most " + MAX_PASSWORD_BYTES + " bytes.";
    }
    return "";
  }

  function validateRegister(values) {
    var problems = {};
    var emailProblem = checkEmail(values.email);
    var passwordProblem = checkNewPassword(values.password);
    if (emailProblem) {
      problems["email-error"] = emailProblem;
    }
    if (passwordProblem) {
      problems["password-error"] = passwordProblem;
    } else if (values.password !== values.confirm) {
      problems["confirm-password-error"] = "Passwords do not match.";
    }
    return problems;
  }

  function validateLogin(values) {
    var problems = {};
    var emailProblem = checkEmail(values.email);
    if (emailProblem) {
      problems["email-error"] = emailProblem;
    }
    if (values.password === "") {
      problems["password-error"] = "Enter your password.";
    }
    return problems;
  }

  /* ---- messages: textContent is used so text from the server can never become markup ---- */

  function setText(id, text) {
    var element = document.getElementById(id);
    if (element) {
      element.textContent = text;
    }
  }

  function clearMessages() {
    MESSAGE_IDS.forEach(function (id) {
      setText(id, "");
    });
  }

  function refreshLogoutButton() {
    var button = document.getElementById("logout-button");
    if (button) {
      button.hidden = !getToken();
    }
  }

  /* ---- talking to the server ---- */

  function errorFromResponse(status, data) {
    if (status === 401) {
      return "Invalid email or password.";
    }
    var detail = data && (data.detail || data.error || data.message);
    if (typeof detail === "string") {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      return detail
        .map(function (item) {
          return String(item.msg || item).replace(/^Value error, /, "");
        })
        .join(" ");
    }
    return "Something went wrong. Please try again.";
  }

  async function postJson(url, body) {
    var response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    var data = null;
    try {
      data = await response.json();
    } catch (error) {
      /* the body was not JSON */
    }
    return { ok: response.ok, status: response.status, data: data };
  }

  /* An authenticated request: the stored token goes in the Authorization header. */
  async function fetchCurrentUser(token) {
    try {
      var response = await fetch("/me", { headers: { Authorization: "Bearer " + token } });
      return response.ok ? await response.json() : null;
    } catch (error) {
      return null;
    }
  }

  /* ---- wiring a form to validation, the server, and the token ---- */

  function setupForm(options) {
    var form = document.getElementById(options.formId);
    if (!form) {
      return;
    }
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      clearMessages();

      var values = options.readValues();
      var problems = options.validate(values);
      var problemIds = Object.keys(problems);
      problemIds.forEach(function (id) {
        setText(id, problems[id]);
      });
      if (problemIds.length > 0) {
        return;
      }

      var button = form.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        var result = await postJson(options.url, options.buildBody(values));
        if (!result.ok) {
          setText("error-message", errorFromResponse(result.status, result.data));
          return;
        }
        saveToken(result.data.access_token);
        refreshLogoutButton();
        setText("success-message", options.successMessage);
        form.reset();
        var user = await fetchCurrentUser(result.data.access_token);
        if (user) {
          setText("welcome-message", "Signed in as " + user.email + ".");
        }
      } catch (error) {
        setText("error-message", "Could not reach the server. Please try again.");
      } finally {
        button.disabled = false;
      }
    });
  }

  function setupLogout() {
    var button = document.getElementById("logout-button");
    if (!button) {
      return;
    }
    refreshLogoutButton();
    button.addEventListener("click", function () {
      clearToken();
      clearMessages();
      refreshLogoutButton();
      setText("success-message", "You have been logged out.");
    });
  }

  function value(id) {
    var element = document.getElementById(id);
    return element ? element.value : "";
  }

  document.addEventListener("DOMContentLoaded", function () {
    setupLogout();

    setupForm({
      formId: "register-form",
      url: "/register",
      successMessage: "Registration successful!",
      readValues: function () {
        return {
          email: value("email"),
          password: value("password"),
          confirm: value("confirm-password")
        };
      },
      validate: validateRegister,
      buildBody: function (values) {
        return { email: values.email.trim(), password: values.password };
      }
    });

    setupForm({
      formId: "login-form",
      url: "/login",
      successMessage: "Login successful!",
      readValues: function () {
        return { email: value("email"), password: value("password") };
      },
      validate: validateLogin,
      buildBody: function (values) {
        return { email: values.email.trim(), password: values.password };
      }
    });
  });
})();
