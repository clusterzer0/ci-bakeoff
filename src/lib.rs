//! The service: `/healthz` and `/version`. Kept tiny so the build, not the code, is what the bake-off measures.

use axum::{Json, Router, routing::get};
use serde::Serialize;

/// The commit this binary was built from, injected by the stage script (`GIT_SHA`); `dev` when unset.
pub fn git_sha() -> String {
    std::env::var("GIT_SHA").unwrap_or_else(|_| "dev".to_string())
}

#[derive(Serialize)]
struct Version {
    sha: String,
    name: &'static str,
}

async fn healthz() -> &'static str {
    "ok"
}

async fn version() -> Json<Version> {
    Json(Version {
        sha: git_sha(),
        name: env!("CARGO_PKG_NAME"),
    })
}

/// The router, separate from `main` so tests can drive it without a socket.
pub fn app() -> Router {
    Router::new()
        .route("/healthz", get(healthz))
        .route("/version", get(version))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::{body::Body, http::Request};
    use http_body_util::BodyExt;
    use tower::ServiceExt;

    async fn get_body(path: &str) -> (u16, String) {
        let res = app()
            .oneshot(
                Request::builder()
                    .uri(path)
                    .body(Body::empty())
                    .expect("request"),
            )
            .await
            .expect("response");
        let status = res.status().as_u16();
        let bytes = res.into_body().collect().await.expect("body").to_bytes();
        (status, String::from_utf8(bytes.to_vec()).expect("utf8"))
    }

    #[tokio::test]
    async fn healthz_is_ok() {
        assert_eq!(get_body("/healthz").await, (200, "ok".to_string()));
    }

    #[tokio::test]
    async fn version_reports_name_and_sha() {
        let (status, body) = get_body("/version").await;
        assert_eq!(status, 200);
        assert!(body.contains("\"name\":\"bakeoff-service\""), "{body}");
        assert!(body.contains("\"sha\":"), "{body}");
    }

    #[tokio::test]
    async fn unknown_path_is_404() {
        assert_eq!(get_body("/nope").await.0, 404);
    }
}
