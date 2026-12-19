use tokio::net::TcpListener;
use tokio::signal::unix::{SignalKind, signal};

/// Resolves on SIGINT or SIGTERM. `docker stop` sends SIGTERM; without handling it the container waits out the stop timeout.
async fn shutdown() {
    let mut term = signal(SignalKind::terminate()).expect("install SIGTERM handler");
    tokio::select! {
        _ = tokio::signal::ctrl_c() => {}
        _ = term.recv() => {}
    }
}

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let addr = std::env::var("BIND").unwrap_or_else(|_| "0.0.0.0:8080".to_string());
    let listener = TcpListener::bind(&addr).await?;
    eprintln!(
        "bakeoff-service {} listening on {addr}",
        bakeoff_service::git_sha()
    );
    axum::serve(listener, bakeoff_service::app())
        .with_graceful_shutdown(shutdown())
        .await
}
// t2-dryrun round 1 fail-smoke
// t2-dryrun done: clear injection
// t2-prime round 1 warm
// t2-prime round 2 warm
// t2-prime done: clear injection
// 2026-12-19-trial2 round 1 warm
// 2026-12-19-trial2 round 2 cold
// 2026-12-19-trial2 round 3 warm
// 2026-12-19-trial2 round 4 cold
// 2026-12-19-trial2 round 5 warm
// 2026-12-19-trial2 round 6 warm
// 2026-12-19-trial2 round 7 fail-test
// 2026-12-19-trial2 round 8 warm
// 2026-12-19-trial2 round 9 fail-smoke
// 2026-12-19-trial2 round 10 fail-test
// 2026-12-19-trial2 round 11 cold
// 2026-12-19-trial2 round 12 fail-smoke
// 2026-12-19-trial2 round 13 warm
// 2026-12-19-trial2 round 14 cold
// 2026-12-19-trial2 done: clear injection
// webhook-latency push 1 1797645298
// webhook-latency push 2 1797645361
// webhook-latency push 3 1797645454
// webhook-latency push 4 1797645516
// webhook-latency push 5 1797645633
// t2-verify round 1 fail-smoke
// t2-verify done: clear injection
// merged-step experiment round 1
// merged-step experiment round 2
// merged-step experiment round 3
// merged-step experiment round 4
