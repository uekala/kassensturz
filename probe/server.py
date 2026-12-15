import http.server, json, ssl, sys, urllib.parse
ITEMS = [{"id": 5, "title": "2 neue Buchungen", "message": "−12,34 € Erfundener Markt (Girokonto)\n+1.500,00 € Erfundene Firma (Girokonto)", "kind": "bookings", "target": "transactions"},
         {"id": 6, "title": "Vertrag wird teurer", "message": "Zuletzt 15,99 € statt 13,99 €", "kind": "hints", "target": "contract:abc"},
         {"id": 7, "title": "Deine Woche", "message": "ausgeblendet", "kind": "reviews", "target": "analysis"}]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        after = int(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("after", ["0"])[0])
        ok = self.headers.get("Authorization") == "Bearer gut"
        rows = [i for i in ITEMS if i["id"] > after]
        body = json.dumps({"items": rows, "after": rows[-1]["id"] if rows else after} if ok else {}).encode()
        self.send_response(200 if ok else 401); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        print("ANFRAGE", self.path, ok, flush=True)
s = http.server.ThreadingHTTPServer(("0.0.0.0", 8443), H)
c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain("probe/tls/s.pem", "probe/tls/s.key")
s.socket = c.wrap_socket(s.socket, server_side=True); s.serve_forever()
