/* D3：接管选择卡，读 SSE，逐字渲染。D5：同步侧栏状态。 */
(() => {
  let busy = false;

  function ensureHost() {
    let host = document.getElementById("stream-host");
    if (!host) {
      host = document.createElement("section");
      host.id = "stream-host";
      host.className = "stream";
      host.setAttribute("aria-live", "polite");
      const choices = document.querySelector(".choices");
      choices.parentNode.insertBefore(host, choices.nextSibling);
    }
    return host;
  }

  function setBusy(state) {
    busy = state;
    document.querySelectorAll("a.choice").forEach((el) => {
      el.classList.toggle("choice--busy", state);
      if (state) el.setAttribute("aria-disabled", "true");
      else el.removeAttribute("aria-disabled");
    });
  }

  function parseFrame(frame) {
    let event = "message";
    let data = "";
    for (const line of frame.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data += line.slice(5).trim();
    }
    if (!data) return null;
    try {
      return { event, data: JSON.parse(data) };
    } catch {
      return null;
    }
  }

  function setStateNote(text) {
    const note = document.querySelector("[data-state-note]");
    if (note) note.textContent = text || "";
  }

  function applyState(characters, deltas) {
    if (characters) {
      for (const [name, attrs] of Object.entries(characters)) {
        for (const [field, value] of Object.entries(attrs || {})) {
          const el = document.querySelector(
            `[data-char="${name}"][data-field="${field}"]`
          );
          if (el) el.textContent = value;
        }
      }
    }
    if (deltas && deltas.length) {
      const parts = deltas.map(
        (d) => `${d.character || "状态"}·${d.field}：${d.from} → ${d.to}`
      );
      setStateNote(parts.join("；"));
    }
  }

  async function run(choiceId) {
    if (busy) return;
    setBusy(true);
    setStateNote("");

    const host = ensureHost();
    host.hidden = false;

    const label = document.createElement("p");
    label.className = "stream__label";
    label.textContent = "正在校验并生成…";

    const body = document.createElement("div");
    body.className = "prose stream__body";

    let meta = null;
    let degraded = false;

    host.replaceChildren(label, body);

    try {
      const resp = await fetch(`/api/choose/${choiceId}`, {
        headers: { Accept: "text/event-stream" },
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let done = null;

      while (true) {
        const { value, done: eof } = await reader.read();
        if (eof) break;

        buffer += decoder.decode(value, { stream: true });

        let idx;
        while ((idx = buffer.indexOf("\n\n")) >= 0) {
          const frame = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);

          const ev = parseFrame(frame);
          if (!ev) continue;

          if (ev.event === "meta") {
            meta = ev.data;
            label.textContent = meta.cached ? "已从缓存回放" : "正在生成…";
          } else if (ev.event === "token") {
            body.textContent += ev.data.t;
            window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
          } else if (ev.event === "state_update") {
            applyState(ev.data.characters, ev.data.deltas);
            label.textContent = "状态已更新";
          } else if (ev.event === "degraded") {
            degraded = true;
            label.textContent = "模型不可用，已回退到占位文本";
          } else if (ev.event === "done") {
            done = ev.data;
          } else if (ev.event === "error") {
            throw new Error(ev.data.message || "stream error");
          }
        }
      }

      if (done && done.next_node_id) {
        label.textContent = "生成完成，正在打开…";
        setTimeout(() => {
          window.location.href = `/read/${done.next_node_id}`;
        }, 600);
      } else {
        label.textContent = degraded
          ? "降级结束：未配置密钥或调用失败，内容未保存"
          : "生成结束（内容未保存，D5 会写入快照）";
        if (!done || !done.snapshot_id) {
          setStateNote("此分支尚未保存（D7 会把生成内容落库）");
        }
        setBusy(false);
      }
    } catch (err) {
      label.textContent = "出错了，再点一次重试";
      body.textContent = "";
      setBusy(false);
    }
  }

  document.querySelectorAll("a.choice").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (el.hasAttribute("data-pending")) return; // 作者还没写：读者不触发生成
      const id = el.dataset.choiceId;
      if (!id) return;
      e.preventDefault();
      run(id);
    });
  });
})();