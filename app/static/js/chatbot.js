// Widget Asisten KlasiFas (FAQ-first + Gemini fallback). Semua teks dirender via textContent (anti-XSS).
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    var root = document.getElementById("kf-chat");
    if (!root) {
        return;
    }

    var panel = document.getElementById("kf-chat-panel");
    var toggle = document.getElementById("kf-chat-toggle");
    var closeButton = document.getElementById("kf-chat-close");
    var categorySelect = document.getElementById("kf-chat-category");
    var messages = document.getElementById("kf-chat-messages");
    var suggestions = document.getElementById("kf-chat-suggestions");
    var form = document.getElementById("kf-chat-form");
    var input = document.getElementById("kf-chat-input");
    var counter = document.getElementById("kf-chat-counter");
    var sendButton = document.getElementById("kf-chat-send");

    var DEFAULT_CHIPS = [
        "Bagaimana cara melapor?",
        "Cara melacak tiket?",
        "Bantu saya menulis keluhan"
    ];
    var SOURCE_LABELS = {
        faq: "FAQ",
        ai: "AI",
        fallback: "Fallback"
    };

    // Riwayat percakapan di sisi klien dibatasi 6 item terbaru untuk fallback AI.
    var history = [];
    var busy = false;
    var faqLoaded = false;

    root.hidden = false;

    function updateCounter() {
        if (counter && input) {
            counter.textContent = input.value.length + " / 1000";
        }
    }

    function renderChips(questions) {
        if (!suggestions) {
            return;
        }
        while (suggestions.firstChild) {
            suggestions.removeChild(suggestions.firstChild);
        }
        var items = questions && questions.length ? questions.slice(0, 4) : DEFAULT_CHIPS;
        items.forEach(function (qText) {
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "kf-chat__chip";
            btn.textContent = qText;
            suggestions.appendChild(btn);
        });
        suggestions.hidden = items.length === 0;
    }

    function loadFaqs(categoryId) {
        var faqUrl = root.dataset.faqEndpoint;
        if (!faqUrl) {
            return;
        }
        if (categoryId) {
            faqUrl += "?category_id=" + encodeURIComponent(categoryId);
        }
        fetch(faqUrl, { credentials: "same-origin" })
            .then(function (resp) {
                return resp.ok ? resp.json() : null;
            })
            .then(function (data) {
                if (!data) {
                    return;
                }
                if (categorySelect && !faqLoaded && Array.isArray(data.categories)) {
                    data.categories.forEach(function (cat) {
                        var opt = document.createElement("option");
                        opt.value = String(cat.id);
                        opt.textContent = cat.code + " - " + cat.name;
                        categorySelect.appendChild(opt);
                    });
                    faqLoaded = true;
                }
                if (Array.isArray(data.faqs)) {
                    var qs = data.faqs.map(function (f) { return f.question; });
                    renderChips(qs);
                }
            })
            .catch(function () {
                // Pertahankan chip bawaan saat gagal memuat FAQ.
            });
    }

    function setOpen(open) {
        panel.hidden = !open;
        toggle.hidden = open;
        toggle.setAttribute("aria-expanded", String(open));
        if (open && !faqLoaded) {
            loadFaqs(categorySelect ? categorySelect.value : "");
        }
        (open ? input : toggle).focus();
    }

    function setBubbleContent(bubble, text, sourceCode) {
        while (bubble.firstChild) {
            bubble.removeChild(bubble.firstChild);
        }
        if (sourceCode && SOURCE_LABELS[sourceCode]) {
            var badge = document.createElement("span");
            badge.className = "kf-chat__source kf-chat__source--" + sourceCode;
            badge.textContent = SOURCE_LABELS[sourceCode];
            bubble.appendChild(badge);
        }
        var body = document.createElement("span");
        body.textContent = text;
        bubble.appendChild(body);
    }

    function addBubble(text, variant, sourceCode) {
        var bubble = document.createElement("div");
        bubble.className = "kf-chat__bubble kf-chat__bubble--" + variant;
        setBubbleContent(bubble, text, sourceCode);
        messages.appendChild(bubble);
        messages.scrollTop = messages.scrollHeight;
        return bubble;
    }

    function send(text) {
        if (busy || !text) {
            return;
        }
        if (text.length > 1000) {
            addBubble("Pesan maksimal 1000 karakter.", "bot kf-chat__bubble--error");
            return;
        }

        busy = true;
        sendButton.disabled = true;
        suggestions.hidden = true;
        addBubble(text, "user");
        input.value = "";
        updateCounter();
        var pending = addBubble("Sedang memproses...", "bot");

        var payload = {
            message: text,
            history: history.slice(-6)
        };
        if (categorySelect && categorySelect.value) {
            payload.category_id = Number(categorySelect.value);
        }

        fetch(root.dataset.endpoint, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": root.dataset.csrf
            },
            body: JSON.stringify(payload)
        })
            .then(function (response) {
                return response.json().catch(function () {
                    return { error: "Sesi mungkin berakhir. Muat ulang halaman lalu coba lagi." };
                });
            })
            .then(function (data) {
                if (data.reply) {
                    setBubbleContent(pending, data.reply, data.source);
                    history.push({ role: "user", text: text }, { role: "model", text: data.reply });
                } else {
                    setBubbleContent(pending, data.error || "Terjadi kesalahan.");
                    pending.classList.add("kf-chat__bubble--error");
                    input.value = text;
                    updateCounter();
                }
            })
            .catch(function () {
                setBubbleContent(pending, "Koneksi bermasalah. Silakan coba lagi.");
                pending.classList.add("kf-chat__bubble--error");
                input.value = text;
                updateCounter();
            })
            .finally(function () {
                busy = false;
                sendButton.disabled = false;
                messages.scrollTop = messages.scrollHeight;
            });
    }

    updateCounter();
    toggle.addEventListener("click", function () { setOpen(true); });
    closeButton.addEventListener("click", function () { setOpen(false); });
    if (categorySelect) {
        categorySelect.addEventListener("change", function () {
            loadFaqs(categorySelect.value);
        });
    }
    panel.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            setOpen(false);
        }
    });
    form.addEventListener("submit", function (event) {
        event.preventDefault();
        send(input.value.trim());
    });
    input.addEventListener("input", updateCounter);
    input.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            send(input.value.trim());
        }
    });
    suggestions.addEventListener("click", function (event) {
        var chip = event.target.closest(".kf-chat__chip");
        if (chip) {
            send(chip.textContent.trim());
        }
    });
});
