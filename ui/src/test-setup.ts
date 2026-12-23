import { configure } from "@testing-library/react";

// The build box is often heavily loaded: give findBy*/waitFor room before they give up.
configure({ asyncUtilTimeout: 10000 });
