import type { Messages } from "../fr";
import { account } from "./account";
import { admin } from "./admin";
import { albums } from "./albums";
import { auth } from "./auth";
import { branding } from "./branding";
import { core } from "./core";
import { mailTemplates } from "./emails";
import { errors } from "./errors";
import { photos } from "./photos";
import { space } from "./space";

/** English UI copy, one file per area. Mirrors `fr/` key for key (the `Messages` type enforces it). */
export const en: Messages = {
  ...core,
  ...errors,
  ...auth,
  ...space,
  ...photos,
  ...albums,
  ...account,
  ...admin,
  ...branding,
  ...mailTemplates,
};
