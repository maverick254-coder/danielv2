const apiBaseUrl = import.meta.env.VITE_DANIEL_API_BASE_URL || "http://127.0.0.1:5000";
const chatEndpoint = `${apiBaseUrl.replace(/\/$/, "")}/api/chat`;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function postChatMessage(message) {
    const response = await fetch(chatEndpoint, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({message}),
    });

    let payload = {};
    try {
        payload = await response.json();
    } catch (error) {
        payload = {};
    }

    return {response, payload};
}

async function pollChatTask(pollPath) {
    const pollUrl = `${apiBaseUrl.replace(/\/$/, "")}${pollPath}`;

    for (let attempt = 0; attempt < 60; attempt += 1) {
        const response = await fetch(pollUrl);
        const payload = await response.json();

        if (payload.status === "completed" && payload.message) {
            return payload.message;
        }

        if (payload.status === "failed") {
            throw new Error(payload.error || "Daniel could not complete the request.");
        }

        await sleep(1000);
    }

    throw new Error("Daniel is still working on that request. Please try again in a moment.");
}

async function run(prompt) {
    const {response, payload} = await postChatMessage(prompt);

    if (response.status === 202) {
        if (payload.poll) {
            return pollChatTask(payload.poll);
        }

        if (payload.ack) {
            return payload.ack;
        }

        throw new Error("Daniel accepted the request but did not return a polling path.");
    }

    if (!response.ok) {
        throw new Error(payload.message || payload.error || `Daniel request failed with status ${response.status}`);
    }

    if (payload.message) {
        return payload.message;
    }

    throw new Error("Daniel did not return a response message.");
}

export default run;
