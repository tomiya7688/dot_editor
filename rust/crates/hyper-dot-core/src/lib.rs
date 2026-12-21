//! Rust core for the Hyper Dot project and rendering model.
//!
//! This crate is the canonical implementation target. The Python editor remains
//! available as a reference implementation and GUI during the migration.

#![forbid(unsafe_code)]

mod alpha_composite;
pub mod canvas;
pub mod canvas_limits;
pub mod dot_art_png;
mod field_bounds;
mod field_patch;
mod flood_region;
mod history_stack;
pub mod image_codec_error;
mod image_export;
pub mod image_fit;
pub mod image_import;
pub mod layer_error;
pub mod layered_canvas;
mod layered_canvas_edit;
mod layered_canvas_render;
mod layered_project_json;
pub mod palette_store;
mod png_export;
pub mod png_import;
pub mod project_json;
mod project_json_error;
mod project_json_import;
pub mod raster;
pub mod ratio_preset;
mod rational_coordinate;
pub mod resolution;
pub mod resolution_field;
mod split_cell;
mod strict_json;
pub mod ui_prefs;
pub mod webp_codec;

pub use image_export::DEFAULT_JPEG_QUALITY;
pub use strict_json::parse_strict_json;
