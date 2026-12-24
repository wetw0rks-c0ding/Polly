import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { api } from "./api/client";
import { credentials, field, provider, quote } from "./fixtures";
import {
  auth,
  book,
  chapters,
  click,
  json,
  selectOption,
  setupAppTest,
} from "./appTestHelpers";

beforeEach(setupAppTest);

it.each([
  ["azure", "MS_TTS_KEY", "Azure"],
  ["gemini", "GEMINI_API_KEY", "Gemini"],
  ["openai", "OPENAI_API_KEY", "OpenAI"],
] as const)(
  "configures %s in Studio, inspects the open book and clears the key",
  async (id, key, name) => {
    history.replaceState(null, "", "/books/b");
    const status = credentials();
    const configured = status.providers[id];
    const writes = vi.spyOn(Storage.prototype, "setItem");
    const secret = "test-private-value";
    const path = "/api/settings/credentials";
    const requests = vi.fn(async (url: string, init: RequestInit) => {
      if (url === "/api/auth/status") return json(auth);
      if (url === path && init.method === "GET") return json(status);
      if (url === path && init.method === "PUT") {
        configured.configured = true;
        configured.source = "stored";
        for (const f of Object.values(configured.fields)) {
          f.configured = true;
          f.source = "stored";
          if (!f.secret) f.value = "eastus";
        }
        return json(status);
      }
      if (url === path + "/" + id && init.method === "DELETE") {
        configured.configured = false;
        return json(credentials());
      }
      if (url.endsWith("/inspect"))
        return json({
          ...book,
          ...quote,
          inspection_id: "new",
          chapters,
          total_chapters: 3,
        });
      if (url.endsWith("/quote")) return json(quote);
      throw Error(url);
    });
    vi.stubGlobal("fetch", requests);
    vi.mocked(api.providers).mockImplementation(async () => ({
      version: 1,
      providers: [
        provider,
        {
          ...provider,
          id,
          display_name: name,
          available: configured.configured,
          options_schema: {
            version: 1,
            fields: configured.configured
              ? [
                  field("voice_name", {
                    choices: { source: "voices", depends_on: [] },
                  }),
                ]
              : [],
          },
        },
      ],
    }));
    vi.spyOn(api, "choices").mockResolvedValue({
      items: [{ value: "River", label: "River" }],
      default: "River",
      source: "live",
      warning_code: null,
      revision: "1",
    });
    render(<App />);
    await click(name);
    await click("Configure API Key");
    const input = await screen.findByLabelText(key);
    expect(input).toHaveFocus();
    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveAttribute("autocomplete", "off");
    fireEvent.change(input, { target: { value: secret } });
    const values: Record<string, string> = { [key]: secret };
    if (id === "azure") {
      values.MS_TTS_REGION = "eastus";
      fireEvent.change(screen.getByLabelText("MS_TTS_REGION"), {
        target: { value: "eastus" },
      });
    }
    const card = within(screen.getByRole("region", { name }));
    fireEvent.click(card.getByRole("button", { name: "Save" }));
    await card.findByText("Saved");
    expect(input).toHaveValue("");
    expect(input).toHaveAttribute("placeholder", "•••••••• (configured)");
    const put = requests.mock.calls.find(([, init]) => init.method === "PUT")!;
    expect(put[0]).toBe(path);
    expect(new Headers(put[1].headers).get("X-ETA-CSRF")).toBe("bootstrap");
    expect(JSON.parse(String(put[1].body))).toEqual({ provider: id, values });
    await screen.findByText("River");
    expect(screen.getByRole("button", { name })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await screen.findByLabelText("2");
    const inspection = requests.mock.calls
      .filter(([url]) => url.endsWith("/inspect"))
      .at(-1)!;
    expect(JSON.parse(String(inspection[1].body)).tts).toEqual({
      id,
      options: { voice_name: "River" },
    });
    fireEvent.click(card.getByRole("button", { name: "Clear saved key" }));
    await screen.findByText("Configure API Key");
    expect(screen.getByText("Change book")).toBeInTheDocument();
    expect(screen.queryByLabelText("Chapter range")).toBeNull();
    expect(screen.queryByText("Create audiobook")).toBeNull();
    const del = requests.mock.calls.find(
      ([, init]) => init.method === "DELETE",
    )!;
    expect(del[0]).toBe(path + "/" + id);
    expect(new Headers(del[1].headers).get("X-ETA-CSRF")).toBe("bootstrap");
    expect(api.providers).toHaveBeenCalledTimes(3);
    expect(JSON.stringify(writes.mock.calls)).not.toContain(secret);
    expect(requests.mock.calls.map(([url]) => url).join()).not.toContain(
      secret,
    );
  },
);

it("opens header Settings, respects environment fields and clears drafts on Escape or backdrop", async () => {
  const status = credentials();
  const { azure, gemini, openai } = status.providers;
  azure.fields.MS_TTS_REGION = {
    secret: false,
    configured: true,
    source: "env",
    value: "eastasia",
  };
  azure.source = "env";
  gemini.env_alias_configured = true;
  openai.fields.OPENAI_API_KEY = {
    secret: true,
    configured: true,
    source: "env",
    value: null,
  };
  openai.configured = true;
  openai.source = "env";
  vi.stubGlobal("fetch", async () => json(auth));
  vi.spyOn(api, "credentials").mockResolvedValue(status);
  const save = vi.spyOn(api, "saveCredentials").mockResolvedValue(status);
  render(<App />);
  await click("Settings");
  const region = await screen.findByLabelText("MS_TTS_REGION");
  expect(region).toBeDisabled();
  expect(region).toHaveValue("eastasia");
  expect(screen.getByText(/GOOGLE_API_KEY/)).toBeInTheDocument();
  expect(screen.getByLabelText("GEMINI_API_KEY")).toBeDisabled();
  expect(screen.getByLabelText("OPENAI_API_KEY")).toBeDisabled();
  const key = screen.getByLabelText("MS_TTS_KEY");
  fireEvent.change(key, { target: { value: "new-key" } });
  fireEvent.click(
    within(screen.getByRole("region", { name: "Azure" })).getByText("Save"),
  );
  await screen.findByText("Saved");
  expect(save).toHaveBeenCalledWith({
    provider: "azure",
    values: { MS_TTS_KEY: "new-key" },
  });
  fireEvent.change(key, { target: { value: "draft" } });
  fireEvent.keyDown(key, { key: "Escape" });
  expect(key).toHaveValue("");
  expect(screen.queryByRole("dialog")).toBeNull();
  await click("Settings");
  expect(await screen.findByLabelText("MS_TTS_KEY")).toHaveValue("");
  fireEvent.click(screen.getByRole("dialog"));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it.each([
  ["non_loopback_without_auth", /ETA_AUTH_TOKEN/],
  ["disabled_by_policy", /ETA_UI_CREDENTIALS=0/],
] as const)(
  "shows the %s policy and localized setup in Chinese",
  async (reason, notice) => {
    vi.stubGlobal("fetch", async () => json(auth));
    vi.spyOn(api, "credentials").mockResolvedValue({
      ...credentials(),
      editable: false,
      readonly_reason: reason,
    });
    vi.mocked(api.providers).mockResolvedValue({
      version: 1,
      providers: [{ ...provider, id: "azure", available: false }],
    });
    render(<App />);
    await click("Interface language");
    selectOption("中文");
    expect(await screen.findByText("环境变量示例")).toBeInTheDocument();
    await click("配置密钥");
    const modal = within(
      await screen.findByRole("dialog", { name: "凭据设置" }),
    );
    expect(await modal.findByText(notice)).toBeInTheDocument();
    expect(modal.getByText("云服务 API 密钥")).toBeInTheDocument();
    for (const key of [
      "MS_TTS_KEY",
      "MS_TTS_REGION",
      "GEMINI_API_KEY",
      "OPENAI_API_KEY",
    ])
      expect(modal.getByLabelText(key)).toBeDisabled();
    for (const name of ["Azure", "Gemini", "OpenAI"])
      for (const button of within(
        modal.getByRole("region", { name }),
      ).getAllByText("保存"))
        expect(button).toBeDisabled();
  },
);

it("copies Piper setup examples and reports clipboard failures", async () => {
  vi.stubGlobal("fetch", async () => json(auth));
  vi.mocked(api.providers).mockResolvedValue({
    version: 1,
    providers: [{ ...provider, id: "piper", available: false }],
  });
  const writeText = vi
    .fn()
    .mockResolvedValueOnce(undefined)
    .mockRejectedValueOnce(new Error());
  vi.stubGlobal("navigator", { language: "en", clipboard: { writeText } });
  render(<App />);
  const [wyoming, local] = await screen.findAllByText("Copy");
  fireEvent.click(wyoming);
  await screen.findByText("Copied");
  expect(writeText).toHaveBeenCalledWith("export PIPER_HOST=piper");
  fireEvent.click(local);
  await screen.findByText(/copy it manually/);
  expect(writeText).toHaveBeenCalledWith(
    expect.stringContaining("PIPER_MODEL_DIR"),
  );
});

type LocalEndpoint = {
  id: string;
  url: string;
  label: string;
  local: boolean;
  has_key: boolean;
  allow_private: boolean;
  source: "env" | "stored";
};

const ollamaEndpoint: LocalEndpoint = {
  id: "ollama",
  url: "http://localhost:11434/v1",
  label: "Ollama",
  local: true,
  has_key: false,
  allow_private: false,
  source: "env",
};
const lanEndpoint: LocalEndpoint = {
  id: "lan-box",
  url: "http://192.168.1.20:8880/v1",
  label: "LAN Box",
  local: true,
  has_key: true,
  allow_private: true,
  source: "stored",
};

function stubEndpoints(initial: LocalEndpoint[]) {
  let current = [...initial];
  const requests = vi.fn(
    async (url: string, init: RequestInit = {}): Promise<Response> => {
      const method = init.method ?? "GET";
      if (url === "/api/auth/status") return json(auth);
      if (url === "/api/settings/credentials") return json(credentials());
      if (url === "/api/settings/endpoints" && method === "GET")
        return json({ endpoints: current });
      if (url === "/api/settings/endpoints" && method === "PUT") {
        const body = JSON.parse(String(init.body));
        const previous = current.find((item) => item.id === body.id);
        const saved: LocalEndpoint = {
          id: body.id,
          url: body.url,
          label: previous?.label ?? body.id,
          local: true,
          has_key: body.clear_key ? false : Boolean(body.key) || Boolean(previous?.has_key),
          allow_private: Boolean(body.allow_private),
          source: "stored",
        };
        current = current.some((item) => item.id === body.id)
          ? current.map((item) => (item.id === body.id ? { ...item, ...saved } : item))
          : [...current, saved];
        return json({ endpoints: current });
      }
      if (url.startsWith("/api/settings/endpoints/") && method === "DELETE") {
        const id = url.split("/").at(-1);
        current = current.filter((item) => item.id !== id);
        return json({ endpoints: current });
      }
      throw Error(url + " " + method);
    },
  );
  vi.stubGlobal("fetch", requests);
  return requests;
}

async function openSettings() {
  render(<App />);
  await click("Settings");
}

it("renders local endpoint rows with password keys, lock hints and private-network checkboxes", async () => {
  stubEndpoints([ollamaEndpoint, lanEndpoint]);
  await openSettings();
  const ollama = within(await screen.findByRole("region", { name: "Ollama" }));
  expect(ollama.getByLabelText("URL")).toHaveValue(
    "http://localhost:11434/v1",
  );
  expect(ollama.getByLabelText("URL")).toBeDisabled();
  const ollamaKey = ollama.getByLabelText(/API key/);
  expect(ollamaKey).toHaveAttribute("type", "password");
  expect(ollamaKey).toBeDisabled();
  expect(ollama.getByRole("button", { name: "Save" })).toBeDisabled();
  expect(ollama.queryByRole("checkbox")).toBeNull();
  const lan = within(screen.getByRole("region", { name: "LAN Box" }));
  expect(lan.getByLabelText("URL")).toHaveValue(
    "http://192.168.1.20:8880/v1",
  );
  expect(lan.getByLabelText(/API key/)).toHaveAttribute("type", "password");
  expect(
    lan.getByRole("checkbox", { name: /Allow private network/ }),
  ).toBeChecked();
  expect(
    lan.getByRole("button", { name: "Clear saved endpoint" }),
  ).toBeInTheDocument();
  expect(
    ollama.queryByRole("button", { name: "Clear saved endpoint" }),
  ).toBeNull();
});

it("shows the private-network checkbox for non-loopback custom URLs and slugs the id", async () => {
  stubEndpoints([]);
  await openSettings();
  const custom = within(
    await screen.findByRole("region", {
      name: "Custom OpenAI-compatible server",
    }),
  );
  expect(custom.queryByRole("checkbox")).toBeNull();
  fireEvent.change(custom.getByLabelText("URL"), {
    target: { value: "http://192.168.1.20:8004/v1" },
  });
  expect(
    custom.getByRole("checkbox", { name: /Allow private network/ }),
  ).toBeInTheDocument();
  expect(custom.getByLabelText("ID")).toHaveValue("192_168_1_20");
});

it("saves an endpoint with id, url, key and allow_private and clears the key", async () => {
  const requests = stubEndpoints([lanEndpoint]);
  await openSettings();
  const lan = within(await screen.findByRole("region", { name: "LAN Box" }));
  const key = lan.getByLabelText(/API key/);
  expect(key).toHaveAttribute("type", "password");
  fireEvent.change(key, { target: { value: "secret-key" } });
  fireEvent.click(lan.getByRole("button", { name: "Save" }));
  await screen.findByText("Saved");
  expect(key).toHaveValue("");
  const put = requests.mock.calls.find(([, init]) => init?.method === "PUT")!;
  expect(put[0]).toBe("/api/settings/endpoints");
  expect(new Headers(put[1]?.headers).get("X-ETA-CSRF")).toBe("bootstrap");
  expect(JSON.parse(String(put[1]?.body))).toEqual({
    id: "lan-box",
    url: "http://192.168.1.20:8880/v1",
    key: "secret-key",
    allow_private: true,
  });
});

it("tests the connection, showing Testing then reachable voices and models", async () => {
  stubEndpoints([lanEndpoint]);
  type Probe = {
    ok: boolean;
    models: string[];
    voices: string[];
    error: string | null;
  };
  let resolve!: (value: Probe) => void;
  const pending = new Promise<Probe>((done) => {
    resolve = done;
  });
  vi.spyOn(api, "testEndpoint").mockReturnValue(pending);
  await openSettings();
  const lan = within(await screen.findByRole("region", { name: "LAN Box" }));
  fireEvent.click(lan.getByRole("button", { name: "Test connection" }));
  expect(await lan.findByText("Testing…")).toBeInTheDocument();
  resolve({ ok: true, models: ["m1", "m2", "m3"], voices: ["v1", "v2"], error: null });
  expect(
    await lan.findByText(/Reachable · 2 voices · 3 models/),
  ).toBeInTheDocument();
  expect(api.testEndpoint).toHaveBeenCalledWith({
    id: "lan-box",
    url: "http://192.168.1.20:8880/v1",
    allow_private: true,
  });
});

it("sends a typed key when testing a saved keyed endpoint", async () => {
  stubEndpoints([lanEndpoint]);
  vi.spyOn(api, "testEndpoint").mockResolvedValue({
    ok: true,
    models: [],
    voices: [],
    error: null,
  });
  await openSettings();
  const lan = within(await screen.findByRole("region", { name: "LAN Box" }));
  fireEvent.change(lan.getByLabelText(/API key/), {
    target: { value: "fresh-key" },
  });
  fireEvent.click(lan.getByRole("button", { name: "Test connection" }));
  await waitFor(() => expect(api.testEndpoint).toHaveBeenCalled());
  expect(api.testEndpoint).toHaveBeenCalledWith({
    id: "lan-box",
    url: "http://192.168.1.20:8880/v1",
    key: "fresh-key",
    allow_private: true,
  });
});

it("shows a mapped error when the connection test fails", async () => {
  stubEndpoints([lanEndpoint]);
  vi.spyOn(api, "testEndpoint").mockResolvedValue({
    ok: false,
    models: [],
    voices: [],
    error: "connection_failed",
  });
  await openSettings();
  const lan = within(await screen.findByRole("region", { name: "LAN Box" }));
  fireEvent.click(lan.getByRole("button", { name: "Test connection" }));
  expect(await lan.findByText(/Could not connect/)).toBeInTheDocument();
});

it("clears a saved key without deleting the endpoint", async () => {
  const requests = stubEndpoints([lanEndpoint]);
  await openSettings();
  const lan = within(await screen.findByRole("region", { name: "LAN Box" }));
  fireEvent.click(lan.getByRole("button", { name: "Clear saved key" }));
  await waitFor(() =>
    expect(lan.getByLabelText(/API key/)).toHaveAttribute(
      "placeholder",
      "Enter API key",
    ),
  );
  expect(screen.getByRole("region", { name: "LAN Box" })).toBeInTheDocument();
  expect(
    lan.queryByRole("button", { name: "Clear saved key" }),
  ).toBeNull();
  const put = requests.mock.calls.find(([, init]) => init?.method === "PUT")!;
  expect(put[0]).toBe("/api/settings/endpoints");
  expect(JSON.parse(String(put[1]?.body))).toMatchObject({
    id: "lan-box",
    url: "http://192.168.1.20:8880/v1",
    allow_private: true,
    clear_key: true,
  });
  expect(requests.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(
    false,
  );
});

it("clears a saved endpoint and refreshes the provider catalog", async () => {
  const requests = stubEndpoints([lanEndpoint]);
  await openSettings();
  const lan = within(await screen.findByRole("region", { name: "LAN Box" }));
  fireEvent.click(lan.getByRole("button", { name: "Clear saved endpoint" }));
  await waitFor(() =>
    expect(screen.queryByRole("region", { name: "LAN Box" })).toBeNull(),
  );
  const del = requests.mock.calls.find(([, init]) => init?.method === "DELETE")!;
  expect(del[0]).toBe("/api/settings/endpoints/lan-box");
  await waitFor(() => expect(api.providers).toHaveBeenCalledTimes(2));
});

it("lets the user correct an invalid region without refreshing the catalog", async () => {
  vi.stubGlobal("fetch", async (url: string) => {
    if (url === "/api/auth/status") return json(auth);
    return json({ error: { code: "invalid_region", message: "invalid" } }, 422);
  });
  vi.spyOn(api, "credentials").mockResolvedValue(credentials());
  render(<App />);
  await click("Settings");
  const key = await screen.findByLabelText("MS_TTS_KEY");
  fireEvent.change(key, { target: { value: "draft" } });
  fireEvent.change(screen.getByLabelText("MS_TTS_REGION"), {
    target: { value: "east us" },
  });
  fireEvent.click(
    within(screen.getByRole("region", { name: "Azure" })).getByText("Save"),
  );
  await screen.findByText(/Enter an Azure region code/);
  expect(key).toHaveValue("draft");
  expect(api.providers).toHaveBeenCalledTimes(1);
  await click("Close");
  expect(key).toHaveValue("");
});
