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

/** French UI copy, one file per area. It defines `Messages`, the shape every other locale (`en/`) implements. */
export const fr = {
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

type Widen<T> = T extends string
  ? string
  : T extends readonly (infer U)[]
    ? Widen<U>[]
    : T extends (...a: infer A) => infer R
      ? (...a: A) => Widen<R>
      : { [K in keyof T]: Widen<T[K]> };

/** Shape every locale must implement. */
export type Messages = Widen<typeof fr>;
