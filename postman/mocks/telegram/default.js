// Only the Bot API sendMessage contract used by this tracker is modeled.
// Source: https://core.telegram.org/bots/api#sendmessage
const http = require("http");

function handleRequest(req, res) {
  res.setHeader("Content-Type", "application/json");
  if (req.method === "POST" && req.url === "/botunavailable-token/sendMessage") {
    res.writeHead(500, { "Content-Type": "text/html" });
    res.end("<html>Upstream unavailable</html>");
    return;
  }
  if (req.method === "POST" && req.url === "/botrejected-token/sendMessage") {
    res.writeHead(403);
    res.end(JSON.stringify({ ok: false, error_code: 403, description: "Forbidden" }));
    return;
  }
  if (req.method !== "POST" || req.url !== "/bottest-token/sendMessage") {
    res.writeHead(501);
    res.end(JSON.stringify({ ok: false, description: "Not modeled" }));
    return;
  }
  const body = req.body;
  if (!body || body.chat_id !== "test-channel" || typeof body.text !== "string") {
    res.writeHead(400);
    res.end(JSON.stringify({ ok: false, error_code: 400, description: "Bad Request" }));
    return;
  }
  res.end(JSON.stringify({
    ok: true,
    result: {
      message_id: 123,
      date: 1792198800,
      chat: { id: -123, type: "supergroup", title: "Test channel" },
      text: body.text,
    },
  }));
}

http.createServer(handleRequest).listen(process.env.PORT);
