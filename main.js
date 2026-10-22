// Update these details to personalize your GitHub Pages site.
const profile = {
  initials: "YN",                 // Your initials, shown in the top-left logo
  name: "yandaochen",              // Your display name
  email: "Yandao.Chen24@student.xjtlu.edu.cn",
  githubUsername: "yandaochen"
};

// Apply the profile details to the page.
document.title = `${profile.name} — Student Portfolio`;
document.querySelectorAll(".brand").forEach((logo) => {
  logo.textContent = `${profile.initials}.`;
});

document.querySelectorAll("[data-email-link]").forEach((link) => {
  link.href = `mailto:${profile.email}`;
});

document.querySelectorAll("[data-github-link]").forEach((link) => {
  link.href = `https://github.com/${profile.githubUsername}`;
});

document.querySelectorAll("[data-year]").forEach((element) => {
  element.textContent = new Date().getFullYear();
});

// Mobile navigation toggle.
const menuButton = document.querySelector(".menu-toggle");
const navigation = document.querySelector("#site-nav");

menuButton.addEventListener("click", () => {
  const isOpen = menuButton.getAttribute("aria-expanded") === "true";
  menuButton.setAttribute("aria-expanded", String(!isOpen));
  navigation.classList.toggle("is-open", !isOpen);
});

// Close the mobile menu after selecting a section.
navigation.querySelectorAll("a").forEach((link) => {
  link.addEventListener("click", () => {
    menuButton.setAttribute("aria-expanded", "false");
    navigation.classList.remove("is-open");
  });
});
