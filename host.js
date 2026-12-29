'use strict';
// Runs inside TikTok Studio's own runtime (on Linux under Wine) with ELECTRON_RUN_AS_NODE=1.
// Starts the app's own bridge (login session and request signing stay in there),
// without the app window, and relays its pipe RPC to the OBS script.
const net = require('net');
const cp = require('child_process');
const crypto = require('crypto');

const port = Number(process.env.TT_CTL_PORT);
const token = String(process.env.TT_CTL_TOKEN || '');

const FLAGS = ['--no-sandbox', '--disable-gpu', '--in-process-gpu', '--disable-background-networking',
  '--disable-component-update', '--disable-breakpad', '--disable-crash-reporter',
  '--disable-extensions', '--disable-sync', '--js-flags=--max-old-space-size=192'];

let child = null;
let closing = false;
let req = null;
const queued = [];

function quit() {
  if (closing) return;
  closing = true;
  // Closing the request pipe makes the bridge finish any LIVE room and exit.
  if (req) req.end();
  setTimeout(() => { if (child) child.kill(); process.exit(0); }, req ? 12000 : 0);
}

const ctl = net.createConnection({ host: '127.0.0.1', port }, () => {
  ctl.write(JSON.stringify({ token }) + '\n');
  startBridge();
});
ctl.setEncoding('utf8');
let buffer = '';
ctl.on('data', (chunk) => {
  const lines = (buffer + chunk).split('\n');
  buffer = lines.pop();
  for (const line of lines) {
    if (!line) continue;
    if (req) req.write(line + '\n');
    else queued.push(line);
  }
});
ctl.on('end', quit);
ctl.on('close', quit);
ctl.on('error', quit);

function connectPipe(name, secret, attempts, done) {
  const sock = net.createConnection(name);
  sock.once('connect', () => {
    sock.removeAllListeners('error');
    sock.on('error', quit);
    sock.write(JSON.stringify({ hello: secret }) + '\n');
    done(sock);
  });
  sock.once('error', () => {
    if (attempts <= 0 || closing) return quit();
    setTimeout(() => connectPipe(name, secret, attempts - 1, done), 250);
  });
}

function startBridge() {
  const id = crypto.randomBytes(8).toString('hex');
  const reqPipe = `\\\\.\\pipe\\ttl_req_${id}`;
  const resPipe = `\\\\.\\pipe\\ttl_res_${id}`;
  const secret = crypto.randomBytes(24).toString('hex');
  const env = { ...process.env, TTL_REQ_PIPE: reqPipe, TTL_RES_PIPE: resPipe,
    TTL_PIPE_SECRET: secret, TTL_PARENT_PID: String(process.pid) };
  delete env.ELECTRON_RUN_AS_NODE;
  delete env.TT_CTL_TOKEN;
  delete env.TT_CTL_PORT;
  child = cp.spawn(process.execPath, FLAGS, { env, stdio: 'ignore' });
  child.on('exit', () => process.exit(0));
  child.on('error', () => process.exit(1));

  connectPipe(resPipe, secret, 120, (res) => {
    res.on('data', (chunk) => ctl.write(chunk));
    connectPipe(reqPipe, secret, 40, (sock) => {
      req = sock;
      for (const line of queued.splice(0)) req.write(line + '\n');
    });
  });
}
