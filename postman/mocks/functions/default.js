// Azure's documented manual-trigger contract; no production resources are called.
// https://learn.microsoft.com/azure/azure-functions/functions-manually-run-non-http
const http = require("http");

function handleRequest(req, res) {
  if (req.method !== "POST" || req.url !== "/admin/functions/daily_collection") {
    res.writeHead(501);
  } else if (req.headers["x-functions-key"] !== "test-master-key") {
    res.writeHead(401);
  } else if (!req.body || Object.keys(req.body).length !== 0) {
    res.writeHead(400);
  } else {
    res.writeHead(202);
  }
  res.end();
}

http.createServer(handleRequest).listen(process.env.PORT);
