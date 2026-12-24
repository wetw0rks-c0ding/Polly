import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Copy, KeyRound, LoaderCircle, LockKeyhole, X } from "lucide-react";
import { version as webVersion } from "../package.json";
import { api, message } from "./api/client";
import type {
  CredentialProviderId,
  CredentialsStatusResponse,
  EndpointInfo,
  EndpointsResponse,
  Provider,
  ProviderCredentialStatus,
} from "./api/types";
import { useI18n } from "./i18n";
import { Check, useRequest } from "./shared";

export type SetupProvider = CredentialProviderId | "piper";

const cloud = ["azure", "gemini", "openai"] as const;
const names = { azure: "Azure", gemini: "Gemini", openai: "OpenAI" };
const examples = {
  azure: 'export MS_TTS_KEY="YOUR_KEY"\nexport MS_TTS_REGION="eastus"',
  gemini: 'export GEMINI_API_KEY="YOUR_KEY"',
  openai: 'export OPENAI_API_KEY="YOUR_KEY"',
};

function Snippet({ text }: { text: string }) {
  const { t } = useI18n();
  const [result, setResult] = useState<"copied" | "failed">();
  useEffect(() => {
    if (!result) return;
    const timer = window.setTimeout(() => setResult(undefined), 3000);
    return () => clearTimeout(timer);
  }, [result]);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setResult("copied");
    } catch {
      setResult("failed");
    }
  }
  return (
    <div className="snippet row">
      <code className="flex-1">{text}</code>
      <button type="button" onClick={copy} aria-live="polite">
        <Copy size={14} />
        {result === "copied" ? t("Copied", "已复制") : t("Copy", "复制")}
      </button>
      {result === "failed" && (
        <small role="alert">
          {t(
            "Select the example and copy it manually.",
            "请选中示例并手动复制。",
          )}
        </small>
      )}
    </div>
  );
}

function PiperGuide() {
  const { t } = useI18n();
  return (
    <>
      <strong>
        {t("Piper · Wyoming or local", "Piper · Wyoming 或本地部署")}
      </strong>
      <p>
        {t(
          "For Wyoming, set PIPER_HOST to the server hostname or Docker service name.",
          "使用 Wyoming 时，将 PIPER_HOST 设为服务器主机名或 Docker 服务名。",
        )}
      </p>
      <Snippet text="export PIPER_HOST=piper" />
      <p>
        {t(
          "For local synthesis, unset PIPER_HOST and specify the executable and model directory.",
          "如需本地合成，请取消设置 PIPER_HOST，并指定可执行文件和模型目录。",
        )}
      </p>
      <Snippet
        text={
          "unset PIPER_HOST\nexport PIPER_PATH=/usr/local/bin/piper\nexport PIPER_MODEL_DIR=/opt/piper/models"
        }
      />
    </>
  );
}

export function ProviderSetup({
  provider,
  configure,
}: {
  provider: Provider;
  configure: (id: SetupProvider) => void;
}) {
  const { t, error } = useI18n();
  const { id } = provider;
  if (id === "piper")
    return (
      <div className="setup stack">
        <PiperGuide />
      </div>
    );
  if (id !== "azure" && id !== "gemini" && id !== "openai")
    return (
      <p role="alert">
        {provider.display_name} · {error(provider.reason ?? "not_configured")}
      </p>
    );
  const instructions = {
    azure: t(
      "Enter your Azure Speech key and the region of your Speech resource.",
      "请输入 Azure 语音服务密钥及语音资源所在的区域。",
    ),
    gemini: t(
      "Enter a Gemini API key, or set GEMINI_API_KEY or GOOGLE_API_KEY on the server.",
      "请输入 Gemini API 密钥，或在服务器上设置 GEMINI_API_KEY 或 GOOGLE_API_KEY。",
    ),
    openai: t(
      "Enter an API key for official OpenAI. For a compatible server, see Settings.",
      "请输入 OpenAI 官方 API 密钥。如需使用兼容服务，请查看凭据设置。",
    ),
  };
  return (
    <div className="setup stack">
      <strong>
        {t("Set up ", "配置 ")}
        {names[id]}
      </strong>
      <p>{instructions[id]}</p>
      <button
        type="button"
        className="primary self-start"
        aria-haspopup="dialog"
        onClick={() => configure(id)}
      >
        <KeyRound size={16} />
        {t("Configure API Key", "配置密钥")}
      </button>
      <details>
        <summary>{t("Environment variable example", "环境变量示例")}</summary>
        <Snippet text={examples[id]} />
      </details>
    </div>
  );
}

function Badge({ status }: { status: ProviderCredentialStatus }) {
  const { t } = useI18n();
  const labels = {
    env: t("Configured (Environment)", "已配置（环境变量）"),
    stored: t("Configured (Saved in UI)", "已配置（界面保存）"),
    mixed: t("Mixed (Env + UI)", "混合配置（环境变量和界面）"),
    unset: t("Not configured", "未配置"),
  };
  const source = status.configured ? status.source : "unset";
  return (
    <span
      className={
        "badge row " +
        (source === "stored"
          ? "succeeded"
          : source === "mixed"
            ? "running"
            : "")
      }
    >
      {source === "env" && <LockKeyhole size={12} />}
      {labels[source]}
    </span>
  );
}

function Policy({ status }: { status: CredentialsStatusResponse }) {
  const { t, error } = useI18n();
  if (status.editable) return null;
  return (
    <p className="notice" role="status">
      {status.readonly_reason === "non_loopback_without_auth"
        ? t(
            "Editing is locked for safety. The server listens on a non-loopback address without ETA_AUTH_TOKEN. Set ETA_AUTH_TOKEN or supply credentials through environment variables. ETA_UI_CREDENTIALS=1 overrides this protection.",
            "为保障安全，已锁定编辑。服务器监听非回环地址且未设置 ETA_AUTH_TOKEN。请设置 ETA_AUTH_TOKEN 或通过环境变量提供凭据。设置 ETA_UI_CREDENTIALS=1 可解除此保护。",
          )
        : status.readonly_reason === "disabled_by_policy"
          ? t(
              "The server disables credential editing with ETA_UI_CREDENTIALS=0.",
              "服务器已通过 ETA_UI_CREDENTIALS=0 禁用凭据编辑。",
            )
          : error("ui_credentials_disabled")}
    </p>
  );
}

function loopbackUrl(raw: string) {
  try {
    const host = new URL(raw).hostname.replace(/^\[|\]$/g, "").toLowerCase();
    return (
      host === "localhost" ||
      host === "::1" ||
      host.startsWith("127.") ||
      host.endsWith(".localhost")
    );
  } catch {
    return true;
  }
}

function endpointSlug(raw: string) {
  try {
    return new URL(raw)
      .hostname.replace(/^\[|\]$/g, "")
      .replace(/[^A-Za-z0-9_-]+/g, "_")
      .replace(/^[_-]+|[_-]+$/g, "")
      .slice(0, 64);
  } catch {
    return "";
  }
}

type EndpointStatus =
  | { kind: "idle" }
  | { kind: "testing" }
  | { kind: "saved" }
  | { kind: "ok"; voices: number; models: number }
  | { kind: "error"; code: string };

function EndpointStatusLine({ status }: { status: EndpointStatus }) {
  const { t, error } = useI18n();
  if (status.kind === "idle")
    return (
      <span className="badge" role="status">
        {t("Not tested", "未测试")}
      </span>
    );
  if (status.kind === "testing")
    return (
      <span className="badge partial row" role="status">
        <LoaderCircle size={12} className="animate-spin" aria-hidden="true" />
        {t("Testing…", "测试中…")}
      </span>
    );
  if (status.kind === "saved")
    return (
      <span className="badge succeeded" role="status">
        {t("Saved", "已保存")}
      </span>
    );
  if (status.kind === "ok")
    return (
      <span className="badge succeeded" role="status">
        ✓ {t("Reachable", "可连接")} · {status.voices} {t("voices", "个声音")}{" "}
        · {status.models} {t("models", "个模型")}
      </span>
    );
  return (
    <span className="badge failed" role="status">
      ✗ {error(status.code)}
    </span>
  );
}

function EndpointRow({
  endpoint,
  onChanged,
}: {
  endpoint?: EndpointInfo;
  onChanged: (next: EndpointsResponse) => void;
}) {
  const { t } = useI18n();
  const custom = endpoint === undefined;
  const [id, setId] = useState(endpoint?.id ?? "");
  const [editedId, setEditedId] = useState(false);
  const [url, setUrl] = useState(endpoint?.url ?? "");
  const [key, setKey] = useState("");
  const [allowPrivate, setAllowPrivate] = useState(
    endpoint?.allow_private ?? false,
  );
  const [status, setStatus] = useState<EndpointStatus>({ kind: "idle" });
  const [busy, setBusy] = useState(false);
  const readOnly = endpoint?.source === "env";
  const name = custom
    ? t("Custom OpenAI-compatible server", "自定义 OpenAI 兼容服务")
    : endpoint.label;
  const target = id.trim() || endpointSlug(url) || "custom";

  function updateUrl(value: string) {
    setUrl(value);
    if (custom && !editedId) setId(endpointSlug(value));
  }

  async function save() {
    if (busy || readOnly) return;
    setBusy(true);
    try {
      const next = await api.saveEndpoint({
        id: target,
        url,
        key,
        allow_private: allowPrivate,
      });
      if (custom) {
        setId("");
        setEditedId(false);
        setUrl("");
        setAllowPrivate(false);
      } else {
        const saved = next.endpoints.find((item) => item.id === target);
        if (saved) {
          setUrl(saved.url);
          setAllowPrivate(saved.allow_private);
        }
      }
      setKey("");
      setStatus({ kind: "saved" });
      onChanged(next);
    } catch (e) {
      setStatus({ kind: "error", code: message(e) });
    } finally {
      setBusy(false);
    }
  }

  async function test() {
    if (busy) return;
    setBusy(true);
    setStatus({ kind: "testing" });
    try {
      const body: {
        id?: string;
        url: string;
        key?: string;
        allow_private: boolean;
      } = { url, allow_private: allowPrivate };
      if (endpoint) body.id = endpoint.id;
      const trimmed = key.trim();
      if (trimmed || !endpoint?.has_key) body.key = trimmed;
      const result = await api.testEndpoint(body);
      setStatus(
        result.ok
          ? {
              kind: "ok",
              voices: result.voices.length,
              models: result.models.length,
            }
          : { kind: "error", code: result.error ?? "invalid_endpoint" },
      );
    } catch (e) {
      setStatus({ kind: "error", code: message(e) });
    } finally {
      setBusy(false);
    }
  }

  async function clear() {
    if (busy || !endpoint || endpoint.source !== "stored") return;
    setBusy(true);
    try {
      onChanged(await api.deleteEndpoint(endpoint.id));
    } catch (e) {
      setStatus({ kind: "error", code: message(e) });
    } finally {
      setBusy(false);
    }
  }

  async function clearKey() {
    if (busy || !endpoint || endpoint.source !== "stored" || !endpoint.has_key)
      return;
    setBusy(true);
    try {
      const next = await api.saveEndpoint({
        id: endpoint.id,
        url,
        allow_private: allowPrivate,
        clear_key: true,
      });
      const saved = next.endpoints.find((item) => item.id === endpoint.id);
      if (saved) {
        setUrl(saved.url);
        setAllowPrivate(saved.allow_private);
      }
      setKey("");
      setStatus({ kind: "saved" });
      onChanged(next);
    } catch (e) {
      setStatus({ kind: "error", code: message(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel stack" aria-label={name}>
      <div className="row justify-between">
        <strong className="row">
          {readOnly && <LockKeyhole size={13} aria-hidden="true" />}
          {name}
        </strong>
        <span
          className={"badge " + (endpoint?.local ? "succeeded" : "")}
        >
          {endpoint?.local ? t("local", "本地") : t("custom", "自定义")}
        </span>
      </div>
      {readOnly && (
        <p className="notice">
          {t(
            "Managed by the server environment. Change it on the server.",
            "此端点由服务器环境变量管理，请在服务器上修改。",
          )}
        </p>
      )}
      <form
        className="stack"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <div className="fields">
          {custom && (
            <label>
              {t("ID", "标识")}
              <input
                type="text"
                value={id}
                maxLength={64}
                spellCheck={false}
                placeholder="custom"
                onChange={(event) => {
                  setEditedId(true);
                  setId(event.target.value);
                }}
              />
            </label>
          )}
          <label className="wide">
            URL
            <input
              type="url"
              value={url}
              maxLength={2048}
              spellCheck={false}
              disabled={readOnly}
              placeholder="http://localhost:8880/v1"
              onChange={(event) => updateUrl(event.target.value)}
            />
          </label>
          {!loopbackUrl(url) && (
            <div className="wide">
              <Check
                label={t(
                  "Allow private network addresses (required for LAN hosts)",
                  "允许私有网络地址（局域网主机需要）",
                )}
                value={allowPrivate}
                onChange={setAllowPrivate}
                disabled={readOnly}
              />
            </div>
          )}
          <label className="wide">
            {t("API key", "API 密钥")}
            <input
              type="password"
              value={key}
              autoComplete="off"
              spellCheck={false}
              maxLength={4096}
              disabled={readOnly}
              placeholder={
                endpoint?.has_key
                  ? t("•••••••• (configured)", "••••••••（已配置）")
                  : custom
                    ? t("Enter API key (optional)", "输入 API 密钥（可选）")
                    : t("Enter API key", "输入 API 密钥")
              }
              onChange={(event) => setKey(event.target.value)}
            />
          </label>
        </div>
        <div className="row">
          <button className="primary" disabled={busy || readOnly}>
            {t("Save", "保存")}
          </button>
          <button
            type="button"
            className="quiet"
            disabled={busy}
            onClick={() => void test()}
          >
            {t("Test connection", "测试连接")}
          </button>
          {endpoint?.source === "stored" && endpoint.has_key && (
            <button
              type="button"
              className="quiet"
              disabled={busy}
              onClick={() => void clearKey()}
            >
              {t("Clear saved key", "清除已保存的密钥")}
            </button>
          )}
          {endpoint?.source === "stored" && (
            <button
              type="button"
              className="quiet"
              disabled={busy}
              onClick={() => void clear()}
            >
              {t("Clear saved endpoint", "清除已保存的端点")}
            </button>
          )}
          <EndpointStatusLine status={status} />
        </div>
      </form>
    </section>
  );
}

function LocalServers({ onUpdated }: { onUpdated: () => void }) {
  const { t } = useI18n();
  const request = useRequest("endpoints", api.endpoints);
  const [updated, setUpdated] = useState<EndpointsResponse>();
  const data = updated ?? request.data;
  const list = data?.endpoints ?? [];
  function changed(next: EndpointsResponse) {
    setUpdated(next);
    onUpdated();
  }
  return (
    <>
      {request.error ? (
        <p role="alert">
          {request.error}{" "}
          <button type="button" onClick={request.reload}>
            {t("Retry", "重试")}
          </button>
        </p>
      ) : !data ? (
        <p role="status">{t("Loading…", "加载中…")}</p>
      ) : null}
      {list.map((endpoint) => (
        <EndpointRow key={endpoint.id} endpoint={endpoint} onChanged={changed} />
      ))}
      <EndpointRow onChanged={changed} />
    </>
  );
}

export function CredentialsModal({
  initialProvider,
  serverVersion,
  onClose,
  onUpdated,
}: {
  initialProvider?: SetupProvider;
  serverVersion?: string;
  onClose: () => void;
  onUpdated: () => void;
}) {
  const { t, error } = useI18n();
  const server = serverVersion?.trim();
  const serverLabel = !server
    ? t("Unavailable", "不可用")
    : server === "source"
      ? t("Source checkout", "源码运行")
      : "v" + server;
  const dialog = useRef<HTMLDialogElement>(null);
  const target = useRef<HTMLElement>(null);
  const request = useRequest("credentials", api.credentials);
  const [updated, setUpdated] = useState<CredentialsStatusResponse>();
  const status = updated ?? request.data;
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{
    id: CredentialProviderId;
    issue?: string;
    cleared?: boolean;
  }>();

  useLayoutEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => {
      for (const input of element.querySelectorAll<HTMLInputElement>(
        'input[type="password"]',
      ))
        input.value = "";
      element.close();
    };
  }, []);
  useLayoutEffect(() => {
    const card = target.current;
    if (!card) return;
    (card.querySelector<HTMLInputElement>("input:enabled") ?? card).focus();
    card.scrollIntoView?.({ block: "nearest" });
  }, [initialProvider, request.data]);

  async function change(
    id: CredentialProviderId,
    form: HTMLFormElement,
    clear = false,
  ) {
    if (busy || !status?.editable) return;
    const values: Record<string, string> = {};
    if (!clear) {
      // FormData excludes disabled, environment-managed fields.
      for (const [key, raw] of new FormData(form)) {
        const value = String(raw).trim();
        if (value) values[key] = value;
      }
      if (!Object.keys(values).length) return;
    }
    setBusy(true);
    setFeedback(undefined);
    try {
      const next = clear
        ? await api.clearCredentials(id)
        : await api.saveCredentials({ provider: id, values });
      form.reset();
      setUpdated(next);
      setFeedback({ id, cleared: clear });
      onUpdated();
    } catch (e) {
      setFeedback({ id, issue: message(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      className="credentials"
      role="dialog"
      aria-modal="true"
      aria-labelledby="credentials-title"
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          onClose();
        }
      }}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="row justify-between credentials-heading">
        <div className="flex-1">
          <h2 id="credentials-title" className="row">
            <KeyRound size={19} />
            {t("Settings", "凭据设置")}
          </h2>
          <small className="row mt-1">
            <span>{t("Web version", "网页版本")} v{webVersion}</span>
            <span>{t("Server version", "服务端版本")} {serverLabel}</span>
          </small>
        </div>
        <button
          className="quiet"
          aria-label={t("Close", "关闭")}
          onClick={onClose}
        >
          <X size={18} />
        </button>
      </div>
      <div className="credentials-body stack">
        {server && server !== "source" && server !== webVersion && (
          <p role="status" className="notice">
            {t(
              "The web and server versions differ. Refresh the page. If running from source, rebuild the WebUI.",
              "网页版本与服务端版本不一致。请刷新页面。若从源码运行，请重新构建网页。",
            )}
          </p>
        )}
        <p>
          {t(
            "API keys are write-only. The server stores them in a private file (0600) and never sends them back. Environment variables take precedence.",
            "API 密钥只可写入。服务器将密钥保存在私有文件（权限 0600）中，绝不会回传。环境变量优先。",
          )}
        </p>
        {status && <Policy status={status} />}
        <h2>{t("Cloud API keys", "云服务 API 密钥")}</h2>
        {request.error ? (
          <p role="alert">
            {request.error}{" "}
            <button onClick={request.reload}>{t("Retry", "重试")}</button>
          </p>
        ) : (
          !status && <p role="status">{t("Loading…", "加载中…")}</p>
        )}
        {status &&
          cloud.map((id) => {
            const provider = status.providers[id];
            const saved =
              provider.source === "stored" || provider.source === "mixed";
            const alias = id === "gemini" && provider.env_alias_configured;
            const editable = status.editable && !alias;
            return (
              <section
                key={id}
                className="panel stack"
                aria-label={names[id]}
                tabIndex={-1}
                ref={initialProvider === id ? target : undefined}
              >
                <div className="row justify-between">
                  <strong>{names[id]}</strong>
                  <Badge status={provider} />
                </div>
                {alias && (
                  <p>
                    {t(
                      "GOOGLE_API_KEY is set in the environment and is read-only.",
                      "环境变量已设置 GOOGLE_API_KEY，此处只读。",
                    )}
                  </p>
                )}
                {id === "openai" && (
                  <p>
                    {t(
                      "This key is only used for official OpenAI (https://api.openai.com/v1), never for custom endpoints.",
                      "此密钥仅用于 OpenAI 官方服务（https://api.openai.com/v1），不会发送至自定义端点。",
                    )}
                  </p>
                )}
                <form
                  className="stack"
                  autoComplete="off"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void change(id, e.currentTarget);
                  }}
                >
                  <div className="fields">
                    {Object.entries(provider.fields).map(([key, field]) => {
                      const region = key === "MS_TTS_REGION";
                      return (
                        <label
                          key={key}
                          className={id === "azure" ? "" : "wide"}
                        >
                          {key}
                          {field.source === "env" && (
                            <LockKeyhole className="inline mx-1" size={13} />
                          )}
                          <input
                            name={key}
                            type={region ? "text" : "password"}
                            autoComplete="off"
                            spellCheck={false}
                            maxLength={4096}
                            key={region ? field.value : key}
                            defaultValue={region ? (field.value ?? "") : ""}
                            placeholder={
                              region
                                ? t(
                                    "e.g. eastus, eastasia",
                                    "例如 eastus、eastasia",
                                  )
                                : field.configured
                                  ? t(
                                      "•••••••• (configured)",
                                      "••••••••（已配置）",
                                    )
                                  : t("Enter API key", "输入 API 密钥")
                            }
                            disabled={
                              busy || !editable || field.source === "env"
                            }
                          />
                        </label>
                      );
                    })}
                  </div>
                  <div className="row">
                    <button
                      className="primary"
                      disabled={
                        busy ||
                        !editable ||
                        Object.values(provider.fields).every(
                          (f) => f.source === "env",
                        )
                      }
                    >
                      {t("Save", "保存")}
                    </button>
                    {saved && status.editable && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={(e) =>
                          void change(id, e.currentTarget.form!, true)
                        }
                      >
                        {t("Clear saved key", "清除已保存的密钥")}
                      </button>
                    )}
                    {feedback?.id === id &&
                      (feedback.issue ? (
                        <span role="alert">{error(feedback.issue)}</span>
                      ) : (
                        <span role="status">
                          {feedback.cleared
                            ? t("Cleared", "已清除")
                            : t("Saved", "已保存")}
                        </span>
                      ))}
                  </div>
                </form>
              </section>
            );
          })}
        <h2>{t("Self-hosted and local services", "自托管与本地服务")}</h2>
        <LocalServers onUpdated={onUpdated} />
        <section
          className="panel stack"
          tabIndex={-1}
          ref={initialProvider === "piper" ? target : undefined}
        >
          <PiperGuide />
        </section>
      </div>
    </dialog>
  );
}
