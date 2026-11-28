use std::{env, path::{Path, PathBuf}, process::Stdio, time::Duration};

use serde_json::{json, Value};
use tokio::{
    io::{AsyncBufReadExt, AsyncWriteExt, BufReader, Lines},
    process::{Child, ChildStdin, ChildStdout, Command},
    sync::{mpsc, oneshot},
    time::{timeout_at, Instant},
};

type Reply = Result<Value, String>;
const TIME_LIMIT: Duration = Duration::from_secs(120);

struct Request {
    method: String,
    params: Value,
    deadline: Instant,
    reply: oneshot::Sender<Reply>,
}

pub struct Bridge(mpsc::Sender<Request>);

impl Bridge {
    pub fn new(resources: PathBuf) -> Self {
        let (queue, receiver) = mpsc::channel(64);
        tauri::async_runtime::spawn(serve(resources, receiver));
        Self(queue)
    }

    pub async fn call(&self, method: String, params: Value) -> Reply {
        let (reply, receiver) = oneshot::channel();
        let deadline = Instant::now() + TIME_LIMIT;
        self.0.try_send(Request { method, params, deadline, reply })
            .map_err(|err| match err {
                mpsc::error::TrySendError::Full(_) => "Сервис занят. Повторите запрос.",
                mpsc::error::TrySendError::Closed(_) => "Сервис CineAI остановлен.",
            }.to_string())?;
        timeout_at(deadline, receiver).await
            .map_err(|_| "Превышено время ожидания ответа CineAI.".to_string())?
            .map_err(|_| "Соединение с сервисом CineAI закрыто.".to_string())?
    }
}

struct Worker {
    _child: Child,
    input: ChildStdin,
    output: Lines<BufReader<ChildStdout>>,
}

fn worker_command(resources: &Path) -> Command {
    if cfg!(debug_assertions) {
        let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        let python = env::var_os("CINEAI_PYTHON")
            .map(PathBuf::from)
            .unwrap_or_else(|| repo.join(".venv/Scripts/python.exe"));
        let mut cmd = Command::new(python);
        cmd.current_dir(&repo).arg("-u").arg(repo.join("cineai_rpc.py"));
        cmd
    } else {
        let directory = resources.join("CineAI-worker");
        let mut cmd = Command::new(directory.join("CineAI-worker.exe"));
        cmd.current_dir(directory);
        if let Some(directory) = env::current_exe().ok().and_then(|p| p.parent().map(Path::to_owned)) {
            cmd.env("CINEAI_ENV", directory.join(".env"));
        }
        cmd
    }
}

impl Worker {
    async fn start(resources: &Path) -> Result<Self, String> {
        let mut command = worker_command(resources);
        #[cfg(windows)]
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        let mut child = command
            .env("PYTHONIOENCODING", "utf-8")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .kill_on_drop(true)
            .spawn().map_err(|e| format!("Не удалось запустить сервис CineAI: {e}"))?;
        let input = child.stdin.take().ok_or("Не удалось открыть входной канал.")?;
        let output = BufReader::new(child.stdout.take().ok_or("Не удалось открыть выходной канал.")?).lines();
        let mut worker = Self { _child: child, input, output };
        loop {
            let event = worker.read().await?;
            match event.get("event").and_then(Value::as_str) {
                Some("ready") => return Ok(worker),
                Some("progress") => continue,
                _ => return Err("Сервис не подтвердил готовность.".into()),
            }
        }
    }

    async fn read(&mut self) -> Result<Value, String> {
        let line = self.output.next_line().await
            .map_err(|e| format!("Ошибка чтения ответа CineAI: {e}"))?
            .ok_or("Сервис CineAI завершил работу.")?;
        serde_json::from_str(&line).map_err(|_| "Сервис вернул некорректный JSON.".into())
    }

    // Transport failures invalidate the process. A validation error from Python does not.
    async fn exchange(&mut self, id: u64, req: &Request) -> Result<Reply, String> {
        let mut line = serde_json::to_vec(&json!({"id": id, "method": req.method, "params": req.params}))
            .map_err(|e| e.to_string())?;
        line.push(b'\n');
        self.input.write_all(&line).await.map_err(|e| e.to_string())?;
        self.input.flush().await.map_err(|e| e.to_string())?;
        loop {
            let mut response = self.read().await?;
            if response.get("event") == Some(&json!("progress")) {
                continue;
            }
            if response.get("id").and_then(Value::as_u64) != Some(id) {
                return Err("Ответ CineAI относится к другому запросу.".into());
            }
            if let Some(error) = response.get("error").and_then(Value::as_str) {
                return Ok(Err(error.to_owned()));
            }
            return response.get_mut("result").map(|v| Ok(v.take()))
                .ok_or_else(|| "Сервис вернул ответ без результата.".into());
        }
    }
}

async fn serve(resources: PathBuf, mut queue: mpsc::Receiver<Request>) {
    let mut worker = None;
    let mut id = 0;
    while let Some(req) = queue.recv().await {
        if req.reply.is_closed() || Instant::now() >= req.deadline {
            continue;
        }
        id += 1;
        let exchange = async {
            let process = match &mut worker {
                Some(process) => process,
                None => worker.insert(Worker::start(&resources).await?),
            };
            process.exchange(id, &req).await
        };
        let reply = match timeout_at(req.deadline, exchange).await {
            Ok(Ok(reply)) => reply,
            outcome => {
                // Discard a broken connection. Never replay a possibly committed mutation.
                worker.take();
                Err(match outcome {
                    Ok(Err(error)) => error,
                    _ => "Превышено время ожидания ответа CineAI.".into(),
                })
            }
        };
        let _ = req.reply.send(reply);
    }
}
