// Shared transport for render and tracking jobs. Auto Rally keeps its own
// persistent polling loop so an analysis can resume after a page refresh.
const jobs = (() => {
  async function request(url, options, fallback = "Request failed") {
    const response = await fetch(url, options);
    const data = await response.json().catch(() => null);
    if (!response.ok || data === null) {
      const detail = typeof data?.detail === "string" ? data.detail : fallback;
      const error = new Error(detail);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function submit(url, body, fallback = "Could not start the job. Check the export settings.") {
    return request(url, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body),
    }, fallback);
  }

  function watch(id, onProgress) {
    return new Promise((resolve, reject) => {
      const stream = new EventSource("/api/progress/" + id);
      function update(data) {
        onProgress(data);
        if (!["done", "cancelled", "error"].includes(data.status)) return false;
        stream.close();
        resolve(data);
        return true;
      }
      stream.onmessage = event => {
        try {
          update(JSON.parse(event.data));
        } catch (error) {
          stream.close();
          reject(error);
        }
      };
      stream.onerror = async () => {
        // One poller owns recovery. Closing the stream stops automatic retries.
        stream.onerror = null;
        stream.close();
        let failures = 0;
        while (true) {
          try {
            if (update(await request("/api/job/" + id))) return;
            failures = 0;
          } catch (error) {
            if (error.status === 404 || ++failures >= 3) {
              reject(new Error("Job status unavailable. Check the output folder before retrying."));
              return;
            }
          }
          await new Promise(resolve => setTimeout(resolve, 750));
        }
      };
    });
  }

  return {request, submit, watch};
})();
