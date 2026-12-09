import TransportWebHID from "@ledgerhq/hw-transport-webhid";

const connect = document.querySelector("#connect");
const status = document.querySelector("#device");
connect.addEventListener("click", async () => {
  if (!navigator.hid) {
    status.textContent = "USB Ledger access requires a browser with WebHID support.";
    return;
  }
  connect.disabled = true;
  let transport;
  try {
    transport = await TransportWebHID.create();
    const response = await transport.send(0xe0, 0x01, 0, 0);
    if (response.length !== 7) throw new Error("Unexpected PQSB version response.");
    const version = Array.from(response.slice(0, 3)).join(".");
    status.textContent = "Device reported app " + version + ", protocol " + response[3] +
      ". Legacy-124 signing is unavailable in this release.";
  } catch (error) {
    status.textContent = "Could not read the PQSB app version. " + error.message;
  } finally {
    try { await transport?.close(); } finally { connect.disabled = false; }
  }
});
