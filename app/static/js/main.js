
document.addEventListener("DOMContentLoaded", () => {

    // Mobile navigation
    const toggle = document.querySelector(".menu-toggle");
    const nav = document.querySelector(".main-nav");

    if (toggle && nav) {
        toggle.addEventListener("click", () => {
            const isOpen = nav.classList.toggle("open");
            toggle.setAttribute("aria-expanded", String(isOpen));
        });

        nav.querySelectorAll("a").forEach(link => {
            link.addEventListener("click", () => {
                nav.classList.remove("open");
                toggle.setAttribute("aria-expanded", "false");
            });
        });
    }

    // Scroll reveal animations
    const revealItems = document.querySelectorAll(".reveal");

    if ("IntersectionObserver" in window) {
        const observer = new IntersectionObserver(entries => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("is-visible");
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12 });

        revealItems.forEach(item => observer.observe(item));
    } else {
        revealItems.forEach(item => item.classList.add("is-visible"));
    }

});

window.updateCartBadge = function updateCartBadge(count) {
    const badge = document.getElementById("header-cart-count");
    if (badge) {
        badge.textContent = String(count);
    }
};

let _toastTimer = null;
window.showShopSageToast = function showShopSageToast(message, actionHref, actionLabel) {
    const toast = document.getElementById("shopsage-toast");
    if (!toast) return;
    toast.replaceChildren();
    const text = document.createElement("span");
    text.textContent = message;
    toast.appendChild(text);
    if (actionHref && actionLabel) {
        const link = document.createElement("a");
        link.href = actionHref;
        link.textContent = actionLabel;
        toast.appendChild(link);
    }
    toast.hidden = false;
    if (_toastTimer) clearTimeout(_toastTimer);
    _toastTimer = setTimeout(() => {
        toast.hidden = true;
    }, 3600);
};
