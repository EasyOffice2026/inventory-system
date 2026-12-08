import { api, type Category, type Location, type Supplier } from "./api";
import { useAsync } from "./ui";

export function useLookups() {
  const res = useAsync(async () => {
    const [categories, suppliers, locations] = await Promise.all([
      api.get<Category[]>("/api/categories"),
      api.get<Supplier[]>("/api/suppliers"),
      api.get<Location[]>("/api/locations"),
    ]);
    return { categories, suppliers, locations };
  }, []);
  return { categories: res.data?.categories ?? [], suppliers: res.data?.suppliers ?? [], locations: res.data?.locations ?? [], reload: res.reload };
}
