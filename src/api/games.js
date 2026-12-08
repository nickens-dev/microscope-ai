export function createGame(input) {
  return requestGame("/api/games", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}

export function listGames() {
  return requestGame("/api/games");
}

export function getGame(id) {
  return requestGame(`/api/games/${encodeURIComponent(id)}`);
}

export function deleteGame(id) {
  return requestGame(`/api/games/${encodeURIComponent(id)}`, { method: "DELETE" });
}

async function requestGame(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Could not reach the game server. Check your connection and try again.");
  }

  if (response.ok && response.status === 204) return;

  let responseBody;
  try {
    responseBody = await response.json();
  } catch {
    throw new Error("The game server returned an unexpected response. Please try again.");
  }

  if (!response.ok) {
    const error = new Error(getErrorMessage(responseBody));
    error.status = response.status;
    throw error;
  }

  return responseBody;
}

function getErrorMessage(responseBody) {
  if (typeof responseBody?.detail === "string") {
    return responseBody.detail;
  }

  if (Array.isArray(responseBody?.detail)) {
    return responseBody.detail
      .map((error) => error.msg)
      .join(" ");
  }

  return "The game request failed. Please try again.";
}

export function listCards(gameId) {
  return requestGame(`/api/games/${encodeURIComponent(gameId)}/cards`);
}

export function createCard(gameId, input) {
  return requestGame(`/api/games/${encodeURIComponent(gameId)}/cards`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
  });
}

export function updateCard(gameId, cardId, input) {
  return requestGame(`/api/games/${encodeURIComponent(gameId)}/cards/${encodeURIComponent(cardId)}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
  });
}


export function getFlow(gameId) {
  return requestGame(`/api/games/${encodeURIComponent(gameId)}/flow`);
}

export function actOnFlow(gameId, input) {
  return requestGame(`/api/games/${encodeURIComponent(gameId)}/flow/actions`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
  });
}

export function listContributions(gameId) {
  return requestGame(`/api/games/${encodeURIComponent(gameId)}/contributions`);
}

export function cardVersions(gameId, cardId) {
  return requestGame(`/api/games/${encodeURIComponent(gameId)}/cards/${encodeURIComponent(cardId)}/versions`);
}

export const listOracles = () => requestGame('/api/setup/oracles');
export const rollOracle = (id, input={}) => requestGame(`/api/setup/oracles/${encodeURIComponent(id)}/roll`,{
  method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(input),
});
export const listReferenceDecks = () => requestGame('/api/reference/decks');
export const getReferenceDeck = (id, query='', kind='') => requestGame(`/api/reference/decks/${encodeURIComponent(id)}?q=${encodeURIComponent(query)}${kind ? `&kind=${encodeURIComponent(kind)}` : ''}`);
