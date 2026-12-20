document.getElementById("loginForm").addEventListener("submit", async function (e) {
  e.preventDefault();

  const role = document.getElementById("role").value;
  const email = document.getElementById("email").value.trim();
  const password = document.getElementById("password").value.trim();
  const msgBox = document.getElementById("msgBox");

  msgBox.className = "msg-box";
  msgBox.textContent = "";

  try {
    const response = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role, email, password })
    });

    const data = await response.json();

    if (data.success) {
      localStorage.setItem("workpulse_user_id", data.userId);
      localStorage.setItem("workpulse_user_role", data.role);
      msgBox.className = "msg-box success";
      msgBox.textContent = "Login successful! Opening dashboard...";
      setTimeout(() => {
        window.location.href = "/dashboard";
      }, 400);
    } else {
      msgBox.className = "msg-box error";
      msgBox.textContent = data.message || "Invalid login!";
    }
  } catch (err) {
    msgBox.className = "msg-box error";
    msgBox.textContent = "Server error! Make sure python app.py is running.";
  }
});